from typing import List, Set, Type, Optional, Tuple

from bauh.api.abstract.controller import SoftwareManager, SearchResult, ApplicationContext, UpgradeRequirements, \
    TransactionResult, SoftwareAction
from bauh.api.abstract.disk import DiskCacheLoader
from bauh.api.abstract.handler import ProcessWatcher, TaskManager
from bauh.api.abstract.model import SoftwarePackage, PackageHistory, PackageUpdate
from bauh.commons.html import bold
from bauh.commons.system import ProcessHandler
from bauh.gems.ostree import rpm_ostree
from bauh.gems.ostree.model import OstreePackage


class OstreeManager(SoftwareManager):
    """
    Manages the RPM packages layered on an rpm-ostree system. Changes go through rpm-ostree's D-Bus daemon,
    so polkit asks for the authorization: bauh never needs the root password here.
    """

    def __init__(self, context: ApplicationContext):
        super(OstreeManager, self).__init__(context=context)
        self.i18n = context.i18n
        self.logger = context.logger
        self.enabled = True

    def _read_layered(self) -> List[OstreePackage]:
        booted, pending = rpm_ostree.get_booted_and_pending(rpm_ostree.read_status())
        booted_layered = rpm_ostree.get_layered(booted)
        next_layered = rpm_ostree.get_layered(pending) if pending else booted_layered
        rpms = rpm_ostree.query_rpms(booted_layered)

        pkgs = []
        for req in dict.fromkeys((*booted_layered, *next_layered)):
            name, version, summary = rpms.get(req, (req, None, None))
            status = None

            if req not in next_layered:
                status = 'uninstall'
            elif req not in booted_layered:
                status = 'install'

            pkg = OstreePackage(id=req, name=name, version=version, installed=True, layered=True, pending=status,
                                description=summary)

            if status:
                pkg.description = self.i18n[f'ostree.pending.{status}'] + (f' — {summary}' if summary else '')

            pkgs.append(pkg)

        return pkgs

    def search(self, words: str, disk_loader: Optional[DiskCacheLoader], limit: int = -1, is_url: bool = False) -> SearchResult:
        if is_url or not words.strip():
            return SearchResult.empty()

        layered = {p.name: p for p in self._read_layered()}
        found = rpm_ostree.search(words)

        if limit > 0:
            found = found[:limit]

        base_installed = rpm_ostree.query_rpms(name for name, _ in found if name not in layered)
        res = SearchResult([], [], 0)

        for name, summary in found:
            if name in layered:
                res.installed.append(layered[name])
            elif name in base_installed:
                res.installed.append(OstreePackage(id=name, name=name, version=base_installed[name][1],
                                                   description=summary, installed=True))
            else:
                res.new.append(OstreePackage(id=name, name=name, description=summary))

        res.update_total()
        return res

    def read_installed(self, disk_loader: Optional[DiskCacheLoader], limit: int = -1, only_apps: bool = False,
                       pkg_types: Optional[Set[Type[SoftwarePackage]]] = None, internet_available: bool = None) -> SearchResult:
        pkgs = self._read_layered()
        return SearchResult(pkgs, None, len(pkgs))

    def downgrade(self, pkg: OstreePackage, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        return False

    def upgrade(self, requirements: UpgradeRequirements, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        # layered packages are upgraded together with the base image (see the 'ujust' gem)
        return False

    def _request_reboot(self, watcher: ProcessWatcher):
        watcher.request_reboot(self.i18n['ostree.reboot.required'])

    def install(self, pkg: OstreePackage, root_password: Optional[str], disk_loader: Optional[DiskCacheLoader],
                watcher: ProcessWatcher) -> TransactionResult:
        if not ProcessHandler(watcher).handle_simple(rpm_ostree.install(pkg.id))[0]:
            return TransactionResult.fail()

        pkg.installed, pkg.layered, pkg.pending = True, True, 'install'
        self._request_reboot(watcher)
        return TransactionResult(success=True, installed=[pkg], removed=[])

    def install_rpm_file(self, file_path: str, watcher: ProcessWatcher) -> bool:
        """ layers a local .rpm file (e.g. one already downloaded) """
        if not ProcessHandler(watcher).handle_simple(rpm_ostree.install(file_path))[0]:
            return False

        self._request_reboot(watcher)
        return True

    def uninstall(self, pkg: OstreePackage, root_password: Optional[str], watcher: ProcessWatcher,
                  disk_loader: Optional[DiskCacheLoader]) -> TransactionResult:
        if not ProcessHandler(watcher).handle_simple(rpm_ostree.uninstall(pkg.id))[0]:
            return TransactionResult.fail()

        self._request_reboot(watcher)
        return TransactionResult(success=True, installed=None, removed=[pkg])

    def get_managed_types(self) -> Set[Type[SoftwarePackage]]:
        return {OstreePackage}

    def get_info(self, pkg: OstreePackage) -> dict:
        info = rpm_ostree.query_info(pkg.id) if pkg.installed and pkg.pending != 'install' else {}

        if not info:
            info = {'name': pkg.name, 'summary': pkg.description}

        info['layered'] = self.i18n['yes'] if pkg.layered else self.i18n['no']
        return info

    def get_history(self, pkg: OstreePackage) -> PackageHistory:
        raise Exception(f"'get_history' is not supported by {pkg.__class__.__name__}")

    def is_enabled(self) -> bool:
        return self.enabled

    def set_enabled(self, enabled: bool):
        self.enabled = enabled

    def can_work(self) -> Tuple[bool, Optional[str]]:
        if rpm_ostree.is_available():
            return True, None

        return False, self.i18n['missing_dep'].format(dep=bold('rpm-ostree'))

    def requires_root(self, action: SoftwareAction, pkg: Optional[OstreePackage]) -> bool:
        return False

    def prepare(self, task_manager: Optional[TaskManager], root_password: Optional[str], internet_available: Optional[bool]):
        pass

    def list_updates(self, internet_available: bool) -> List[PackageUpdate]:
        return []

    def list_warnings(self, internet_available: bool) -> Optional[List[str]]:
        pass

    def is_default_enabled(self) -> bool:
        return True

    def launch(self, pkg: OstreePackage):
        pass
