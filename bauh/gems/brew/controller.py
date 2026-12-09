from concurrent.futures import ThreadPoolExecutor
from typing import List, Set, Type, Optional, Tuple

from bauh.api.abstract.controller import SoftwareManager, SearchResult, ApplicationContext, UpgradeRequirements, \
    TransactionResult, SoftwareAction
from bauh.api.abstract.disk import DiskCacheLoader
from bauh.api.abstract.handler import ProcessWatcher, TaskManager
from bauh.api.abstract.model import SoftwarePackage, PackageHistory, PackageUpdate
from bauh.commons.html import bold
from bauh.commons.system import ProcessHandler
from bauh.gems.brew import brew
from bauh.gems.brew.model import BrewPackage

ANALYTICS_URL = 'https://formulae.brew.sh/api/analytics/install-on-request/30d.json'
SEARCH_INFO_LIMIT = 30  # 'brew info' is called for at most this many results of each kind


def map_formula(data: dict) -> BrewPackage:
    installed = data.get('installed') or []
    return BrewPackage(name=data['name'], kind='formula',
                       version=installed[-1]['version'] if installed else None,
                       latest_version=(data.get('versions') or {}).get('stable'),
                       description=data.get('desc'), installed=bool(installed),
                       update=bool(installed) and bool(data.get('outdated')),
                       on_request=any(i.get('installed_on_request') for i in installed) if installed else True,
                       pinned=bool(data.get('pinned')), homepage=data.get('homepage'),
                       license=data.get('license'), tap=data.get('tap'))


def map_info(info: dict) -> List[BrewPackage]:
    return [map_formula(f) for f in info.get('formulae') or ()]  # no casks on Linux


class BrewManager(SoftwareManager):

    def __init__(self, context: ApplicationContext):
        super(BrewManager, self).__init__(context=context)
        self.i18n = context.i18n
        self.logger = context.logger
        self.enabled = True

    def _search_kind(self, kind: str, words: str) -> List[BrewPackage]:
        names = brew.search(kind, words)[:SEARCH_INFO_LIMIT]
        return map_info(brew.read_info(kind, names))

    def popular(self, limit: int = 25) -> List[BrewPackage]:
        """ the formulae installed the most by Homebrew users in the last 30 days (one 'brew info' call) """
        data = self.context.http_client.get_json(ANALYTICS_URL) or {}
        known = brew.available('formula')
        names = [i['formula'] for i in data.get('items') or ()
                 if isinstance(i, dict) and i.get('formula') in known][:limit]

        if not names:
            return []

        rank = {name: idx for idx, name in enumerate(names)}
        pkgs = map_info(brew.read_info('formula', names))
        return sorted(pkgs, key=lambda p: rank.get(p.name, len(rank)))[:limit]

    def search(self, words: str, disk_loader: Optional[DiskCacheLoader], limit: int = -1, is_url: bool = False) -> SearchResult:
        if is_url or not words.strip():
            return SearchResult.empty()

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(self._search_kind, kind, words) for kind in brew.KINDS]

        res = SearchResult([], [], 0)
        for future in futures:
            for pkg in future.result():
                (res.installed if pkg.installed else res.new).append(pkg)

        if limit > 0:
            res.new = res.new[:limit]

        res.update_total()
        return res

    def read_installed(self, disk_loader: Optional[DiskCacheLoader], limit: int = -1, only_apps: bool = False,
                       pkg_types: Optional[Set[Type[SoftwarePackage]]] = None, internet_available: bool = None) -> SearchResult:
        pkgs = map_info(brew.read_installed())
        return SearchResult(pkgs, None, len(pkgs))

    def downgrade(self, pkg: BrewPackage, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        return False

    def upgrade(self, requirements: UpgradeRequirements, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        handler = ProcessHandler(watcher)

        for kind in brew.KINDS:
            names = [r.pkg.name for r in requirements.to_upgrade or () if r.pkg.kind == kind]

            if names and not handler.handle_simple(brew.upgrade(kind, names))[0]:
                return False

        return True

    def install(self, pkg: BrewPackage, root_password: Optional[str], disk_loader: Optional[DiskCacheLoader],
                watcher: ProcessWatcher) -> TransactionResult:
        if not ProcessHandler(watcher).handle_simple(brew.install(pkg.kind, pkg.name))[0]:
            return TransactionResult.fail()

        installed = [p for p in map_info(brew.read_info(pkg.kind, (pkg.name,))) if p.installed] or [pkg]
        return TransactionResult(success=True, installed=installed, removed=[])

    def uninstall(self, pkg: BrewPackage, root_password: Optional[str], watcher: ProcessWatcher,
                  disk_loader: Optional[DiskCacheLoader]) -> TransactionResult:
        if not ProcessHandler(watcher).handle_simple(brew.uninstall(pkg.kind, pkg.name))[0]:
            return TransactionResult.fail()

        return TransactionResult(success=True, installed=None, removed=[pkg])

    def get_managed_types(self) -> Set[Type[SoftwarePackage]]:
        return {BrewPackage}

    def get_info(self, pkg: BrewPackage) -> dict:
        return {'name': pkg.name, 'kind': self.i18n[f'gem.brew.type.brew_{pkg.kind}.label'],
                'description': pkg.description, 'version': pkg.version, 'latest_version': pkg.latest_version,
                'homepage': pkg.homepage, 'license': pkg.license, 'tap': pkg.tap,
                'pinned': self.i18n['yes'] if pkg.pinned else self.i18n['no']}

    def get_history(self, pkg: BrewPackage) -> PackageHistory:
        raise Exception(f"'get_history' is not supported by {pkg.__class__.__name__}")

    def is_enabled(self) -> bool:
        return self.enabled

    def set_enabled(self, enabled: bool):
        self.enabled = enabled

    def can_work(self) -> Tuple[bool, Optional[str]]:
        if brew.is_usable():
            return True, None

        return False, self.i18n['missing_dep'].format(dep=bold('brew'))

    def requires_root(self, action: SoftwareAction, pkg: Optional[BrewPackage]) -> bool:
        return False

    def prepare(self, task_manager: Optional[TaskManager], root_password: Optional[str], internet_available: Optional[bool]):
        pass

    def list_updates(self, internet_available: bool) -> List[PackageUpdate]:
        return [PackageUpdate(pkg_id=p.id, version=p.latest_version, pkg_type=p.get_type(), name=p.name)
                for p in map_info(brew.read_installed()) if p.update and not p.pinned]

    def list_warnings(self, internet_available: bool) -> Optional[List[str]]:
        pass

    def is_default_enabled(self) -> bool:
        return True

    def launch(self, pkg: BrewPackage):
        pass
