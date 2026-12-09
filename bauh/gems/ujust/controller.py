import shutil
from typing import List, Set, Type, Optional, Tuple, Generator

from bauh.api.abstract.controller import SoftwareManager, SearchResult, ApplicationContext, UpgradeRequirements, \
    TransactionResult, SoftwareAction
from bauh.api.abstract.disk import DiskCacheLoader
from bauh.api.abstract.handler import ProcessWatcher, TaskManager
from bauh.api.abstract.model import SoftwarePackage, PackageHistory, PackageUpdate, CustomSoftwareAction
from bauh.commons.html import bold
from bauh.commons.system import ProcessHandler, SimpleProcess
from bauh.gems.ujust import get_icon_path, ASKPASS_SCRIPT, ASKPASS_PASSWORD_VAR, updates
from bauh.gems.ujust.model import UjustUpdate

GRAPHICAL_ASKPASS = ('ksshaskpass', 'lxqt-openssh-askpass', 'ssh-askpass',
                     '/usr/libexec/openssh/gnome-ssh-askpass', '/usr/libexec/openssh/ssh-askpass')


class UjustManager(SoftwareManager):
    """
    Shows the system image update 'ujust update' would deploy and runs it (it updates Flatpaks and Homebrew too).
    """

    def __init__(self, context: ApplicationContext):
        super(UjustManager, self).__init__(context=context)
        self.i18n = context.i18n
        self.logger = context.logger
        self.enabled = True
        self._available: Optional[bool] = None
        self._custom_actions: Optional[Tuple[CustomSoftwareAction, ...]] = None

    @staticmethod
    def _find_graphical_askpass() -> Optional[str]:
        for cmd in GRAPHICAL_ASKPASS:
            path = shutil.which(cmd)

            if path:
                return path

    def _check_pending(self) -> List[UjustUpdate]:
        try:
            pkgs = [UjustUpdate(p) for p in updates.check_system()]
        except Exception:
            self.logger.exception('Could not check pending ujust updates')
            return []

        for pkg in pkgs:
            if pkg.component == 'system':
                pkg.name = self.i18n['ujust.system_image']
                pkg.description = self.i18n['ujust.system_image.desc']

        return pkgs

    def search(self, words: str, disk_loader: Optional[DiskCacheLoader], limit: int = -1, is_url: bool = False) -> SearchResult:
        return SearchResult.empty()

    def read_installed(self, disk_loader: Optional[DiskCacheLoader], limit: int = -1, only_apps: bool = False,
                       pkg_types: Optional[Set[Type[SoftwarePackage]]] = None, internet_available: bool = None) -> SearchResult:
        if internet_available is False:
            return SearchResult([], None, 0)

        pkgs = self._check_pending()
        return SearchResult(pkgs, None, len(pkgs))

    def downgrade(self, pkg: UjustUpdate, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        return False

    def _run_ujust_update(self, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        askpass = self._find_graphical_askpass()
        extra_env = {'SUDO_ASKPASS': askpass or ASKPASS_SCRIPT}

        if not askpass and root_password is not None:
            extra_env[ASKPASS_PASSWORD_VAR] = root_password

        # 'setsid' detaches ujust from bauh's terminal (if any), so its 'sudo' calls ask through SUDO_ASKPASS
        proc = SimpleProcess(['setsid', '-w', 'ujust', 'update'], extra_env=extra_env)
        return ProcessHandler(watcher).handle_simple(proc)[0]

    def upgrade(self, requirements: UpgradeRequirements, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        if not watcher.request_confirmation(title=self.i18n['ujust.upgrade.all.title'],
                                            body=self.i18n['ujust.upgrade.all.body'].format(bold('ujust update'))):
            return False

        if not self._run_ujust_update(root_password, watcher):
            return False

        watcher.request_reboot(self.i18n['ujust.reboot.required'])
        return True

    def run_update(self, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        """custom action: runs 'ujust update' even when nothing pending was detected"""
        if not self._run_ujust_update(root_password, watcher):
            return False

        _, staged = updates.read_system_status()

        if staged:
            watcher.request_reboot(self.i18n['ujust.reboot.required'])

        return True

    def gen_custom_actions(self) -> Generator[CustomSoftwareAction, None, None]:
        if self._custom_actions is None:
            self._custom_actions = (CustomSoftwareAction(i18n_label_key='ujust.action.update',
                                                         i18n_status_key='ujust.action.update.status',
                                                         i18n_description_key='ujust.action.update.desc',
                                                         i18n_confirm_key='ujust.action.update.confirm',
                                                         manager=self,
                                                         manager_method='run_update',
                                                         icon_path=get_icon_path(),
                                                         requires_root=not self._find_graphical_askpass(),
                                                         requires_internet=True),)

        yield from self._custom_actions

    def uninstall(self, pkg: UjustUpdate, root_password: Optional[str], watcher: ProcessWatcher,
                  disk_loader: Optional[DiskCacheLoader]) -> TransactionResult:
        return TransactionResult.fail()

    def install(self, pkg: UjustUpdate, root_password: Optional[str], disk_loader: Optional[DiskCacheLoader],
                watcher: ProcessWatcher) -> TransactionResult:
        return TransactionResult.fail()

    def get_managed_types(self) -> Set[Type[SoftwarePackage]]:
        return {UjustUpdate}

    def get_info(self, pkg: UjustUpdate) -> dict:
        return {'name': pkg.name, 'component': self.i18n[f'gem.ujust.type.ujust_{pkg.component}.label'],
                'id': pkg.id, 'version': pkg.version, 'latest_version': pkg.latest_version,
                'command': 'ujust update'}

    def get_history(self, pkg: UjustUpdate) -> PackageHistory:
        raise Exception(f"'get_history' is not supported by {pkg.__class__.__name__}")

    def is_enabled(self) -> bool:
        return self.enabled

    def set_enabled(self, enabled: bool):
        self.enabled = enabled

    def can_work(self) -> Tuple[bool, Optional[str]]:
        if self._available is None:
            self._available = updates.is_ujust_available()

        return (True, None) if self._available else (False, self.i18n['missing_dep'].format(dep=bold('ujust')))

    def requires_root(self, action: SoftwareAction, pkg: Optional[UjustUpdate]) -> bool:
        return action == SoftwareAction.UPGRADE and not self._find_graphical_askpass()

    def prepare(self, task_manager: Optional[TaskManager], root_password: Optional[str], internet_available: Optional[bool]):
        pass

    def list_updates(self, internet_available: bool) -> List[PackageUpdate]:
        if not internet_available:
            return []

        return [PackageUpdate(pkg_id=p.id, version=p.latest_version, pkg_type=p.get_type(), name=p.name)
                for p in self._check_pending()]

    def list_warnings(self, internet_available: bool) -> Optional[List[str]]:
        booted, staged = updates.read_system_status()

        if staged:
            if staged != booted:
                return [self.i18n['ujust.warning.staged'].format(bold(staged))]

            return [self.i18n['ujust.warning.pending_changes']]

    def is_default_enabled(self) -> bool:
        return True

    def launch(self, pkg: UjustUpdate):
        pass
