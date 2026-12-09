from concurrent.futures import ThreadPoolExecutor
from typing import List, Set, Type, Optional, Tuple, Dict

from bauh.api.abstract.controller import SoftwareManager, SearchResult, ApplicationContext, UpgradeRequirements, \
    TransactionResult, SoftwareAction
from bauh.api.abstract.disk import DiskCacheLoader
from bauh.api.abstract.handler import ProcessWatcher, TaskManager
from bauh.api.abstract.model import SoftwarePackage, PackageHistory, PackageUpdate
from bauh.api.abstract.view import MessageType
from bauh.commons.html import bold
from bauh.commons.system import ProcessHandler
from bauh.gems.cargo import cargo
from bauh.gems.cargo.model import CargoPackage

SEARCH_LIMIT = 20  # crates read from crates.io for each search (most crates are libraries and get filtered out)
BIN_CHECK_WORKERS = 4  # parallel requests to know which crates install programs (crates.io asks for moderation)


def clean_description(description: Optional[str]) -> Optional[str]:
    return ' '.join(description.split()) if description else None


class CargoManager(SoftwareManager):
    """
    Rust programs installed with 'cargo install'. Searching only shows the crates that install programs
    (crates.io lists libraries as well). Installing and upgrading compile the crate, so they may take a while.
    """

    def __init__(self, context: ApplicationContext):
        super(CargoManager, self).__init__(context=context)
        self.i18n = context.i18n
        self.logger = context.logger
        self.http = context.http_client
        self.enabled = True
        self._bins_cache: Dict[Tuple[str, str], List[str]] = {}

    def _get_bins(self, name: str, version: str) -> Optional[List[str]]:
        key = (name, version)

        if key not in self._bins_cache:
            try:
                bins = cargo.get_bin_names(self.http, name, version)
            except Exception:
                self.logger.exception(f"Could not read the programs of the crate '{name}' ({version})")
                return None

            if bins is None:
                return None

            self._bins_cache[key] = bins

        return self._bins_cache[key]

    def _read_installed(self, online: bool) -> List[CargoPackage]:
        installed = cargo.read_installed()
        crates = {}

        if online:
            try:
                crates = cargo.get_crates(self.http, (c['name'] for c in installed if cargo.is_registry(c)))
            except Exception:
                self.logger.exception('Could not read the installed crates data from crates.io')

        pkgs = []
        for data in installed:
            registry = cargo.is_registry(data)
            crate = crates.get(data['name']) if registry else None
            latest = cargo.get_latest_version(crate) if crate else None
            pkgs.append(CargoPackage(name=data['name'], version=data['version'], latest_version=latest,
                                     installed=True, update=registry and cargo.is_newer(latest, data['version']),
                                     description=clean_description(crate.get('description')) if crate else None,
                                     homepage=crate.get('homepage') if crate else None,
                                     repository=crate.get('repository') if crate else data['source_url'],
                                     downloads=crate.get('downloads') if crate else None,
                                     bins=data['bins'], source='registry' if registry else data['source']))

        return pkgs

    def search(self, words: str, disk_loader: Optional[DiskCacheLoader], limit: int = -1, is_url: bool = False) -> SearchResult:
        if is_url or not words.strip():
            return SearchResult.empty()

        res = self._to_result(cargo.search(self.http, words.strip(), SEARCH_LIMIT))

        if limit > 0:
            res.new = res.new[:limit]

        res.update_total()
        return res

    def popular(self, limit: int = 25) -> List[CargoPackage]:
        """ the most downloaded command line programs on crates.io (the libraries left out) """
        res = self._to_result(cargo.most_downloaded(self.http, limit=limit * 3))
        order = {p.name: idx for idx, p in enumerate((*res.installed, *res.new))}
        return sorted((*res.installed, *res.new), key=lambda p: (-(p.downloads or 0), order[p.name]))[:limit]

    def _to_result(self, crates: List[dict]) -> SearchResult:
        """ the crates that install programs (and the installed ones) as packages """
        installed = {p.name: p for p in self._read_installed(online=False)}
        res = SearchResult([], [], 0)

        to_check = [c for c in crates if c['name'] not in installed and cargo.get_latest_version(c)]

        with ThreadPoolExecutor(max_workers=BIN_CHECK_WORKERS) as executor:
            bins = list(executor.map(lambda c: self._get_bins(c['name'], cargo.get_latest_version(c)), to_check))

        programs = {c['name']: b for c, b in zip(to_check, bins) if b}  # libraries have no programs

        for crate in crates:
            name, latest = crate['name'], cargo.get_latest_version(crate)

            if name in installed:
                pkg = installed[name]
                pkg.latest_version = latest or pkg.version
                pkg.update = pkg.source == 'registry' and cargo.is_newer(latest, pkg.version)
                pkg.description = clean_description(crate.get('description'))
                pkg.homepage, pkg.repository = crate.get('homepage'), crate.get('repository')
                res.installed.append(pkg)
            elif name in programs:
                res.new.append(CargoPackage(name=name, version=latest, latest_version=latest,
                                            description=clean_description(crate.get('description')),
                                            homepage=crate.get('homepage'), repository=crate.get('repository'),
                                            downloads=crate.get('downloads'), bins=programs[name]))

        return res

    def read_installed(self, disk_loader: Optional[DiskCacheLoader], limit: int = -1, only_apps: bool = False,
                       pkg_types: Optional[Set[Type[SoftwarePackage]]] = None, internet_available: bool = None) -> SearchResult:
        pkgs = self._read_installed(online=internet_available is not False)
        return SearchResult(pkgs, None, len(pkgs))

    def downgrade(self, pkg: CargoPackage, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        return False

    def upgrade(self, requirements: UpgradeRequirements, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        handler = ProcessHandler(watcher)

        for req in requirements.to_upgrade or ():
            watcher.change_substatus(self.i18n['cargo.compiling'].format(bold(req.pkg.name)))

            if not handler.handle_simple(cargo.install(req.pkg.name))[0]:
                return False

        return True

    def install(self, pkg: CargoPackage, root_password: Optional[str], disk_loader: Optional[DiskCacheLoader],
                watcher: ProcessWatcher) -> TransactionResult:
        watcher.change_substatus(self.i18n['cargo.compiling'].format(bold(pkg.name)))
        success, output = ProcessHandler(watcher).handle_simple(cargo.install(pkg.name))

        if not success:
            if 'linker' in output and 'not found' in output:
                watcher.show_message(title=self.i18n['error'].capitalize(),
                                     body=self.i18n['cargo.install.no_linker'], type_=MessageType.ERROR)

            return TransactionResult.fail()

        installed = next((p for p in self._read_installed(online=False) if p.name == pkg.name), None)

        if installed:
            installed.description, installed.homepage = pkg.description, pkg.homepage
            installed.repository, installed.latest_version = pkg.repository, installed.version

        return TransactionResult(success=True, installed=[installed or pkg], removed=[])

    def uninstall(self, pkg: CargoPackage, root_password: Optional[str], watcher: ProcessWatcher,
                  disk_loader: Optional[DiskCacheLoader]) -> TransactionResult:
        if not ProcessHandler(watcher).handle_simple(cargo.uninstall(pkg.name))[0]:
            return TransactionResult.fail()

        return TransactionResult(success=True, installed=None, removed=[pkg])

    def get_managed_types(self) -> Set[Type[SoftwarePackage]]:
        return {CargoPackage}

    def get_info(self, pkg: CargoPackage) -> dict:
        bins = pkg.bins

        if not bins and not pkg.installed and pkg.latest_version:
            bins = self._get_bins(pkg.name, pkg.latest_version) or []

        return {'name': pkg.name, 'description': pkg.description, 'version': pkg.version,
                'latest_version': pkg.latest_version, 'programs': ', '.join(bins) or None,
                'homepage': pkg.homepage, 'repository': pkg.repository, 'downloads': pkg.downloads,
                'source': self.i18n[f'cargo.source.{pkg.source}']}

    def get_history(self, pkg: CargoPackage) -> PackageHistory:
        raise Exception(f"'get_history' is not supported by {pkg.__class__.__name__}")

    def is_enabled(self) -> bool:
        return self.enabled

    def set_enabled(self, enabled: bool):
        self.enabled = enabled

    def can_work(self) -> Tuple[bool, Optional[str]]:
        if cargo.get_path():
            return True, None

        return False, self.i18n['missing_dep'].format(dep=bold('cargo'))

    def requires_root(self, action: SoftwareAction, pkg: Optional[CargoPackage]) -> bool:
        return False

    def prepare(self, task_manager: Optional[TaskManager], root_password: Optional[str], internet_available: Optional[bool]):
        pass

    def list_updates(self, internet_available: bool) -> List[PackageUpdate]:
        if not internet_available:
            return []

        return [PackageUpdate(pkg_id=p.id, version=p.latest_version, pkg_type=p.get_type(), name=p.name)
                for p in self._read_installed(online=True) if p.update]

    def list_warnings(self, internet_available: bool) -> Optional[List[str]]:
        pass

    def is_default_enabled(self) -> bool:
        return True

    def launch(self, pkg: CargoPackage):
        pass
