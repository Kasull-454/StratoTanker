import os
import shutil
from concurrent.futures import ThreadPoolExecutor
from typing import List, Set, Type, Optional, Tuple, Generator, Dict

from bauh.api.abstract.controller import SoftwareManager, SearchResult, ApplicationContext, UpgradeRequirements, \
    TransactionResult, SoftwareAction
from bauh.api.abstract.disk import DiskCacheLoader
from bauh.api.abstract.handler import ProcessWatcher, TaskManager
from bauh.api.abstract.model import SoftwarePackage, PackageHistory, PackageUpdate, CustomSoftwareAction
from bauh.api.abstract.view import MessageType, SingleSelectComponent, InputOption, SelectViewType
from bauh.commons.html import bold
from bauh.commons.system import ProcessHandler
from bauh.gems.scramjet import scramjet, get_icon_path, ASKPASS_SCRIPT, ASKPASS_PASSWORD_VAR
from bauh.gems.scramjet.model import ScramjetPackage

GRAPHICAL_ASKPASS = ('ksshaskpass', 'lxqt-openssh-askpass', 'ssh-askpass',
                     '/usr/libexec/openssh/gnome-ssh-askpass', '/usr/libexec/openssh/ssh-askpass')
FETCH_WORKERS = 4

# phrases of scramjet's output telling why an installation stopped
HOST_DEPS_PHRASE = 'Dipendenze di sistema mancanti'
ALIGNMENT_PHRASES = ("container è ancora più indietro", "host è più indietro")


class ScramjetManager(SoftwareManager):
    """
    Programs built from source by scramjet ('.sjpkg' packages, or the former '.scram' recipes) for image based systems: in a distrobox container,
    installed in ~/.local or as an rpm-ostree layer. Installing and upgrading compile, so they may take a while.
    """

    def __init__(self, context: ApplicationContext):
        super(ScramjetManager, self).__init__(context=context)
        self.i18n = context.i18n
        self.logger = context.logger
        self.enabled = True
        self._custom_actions: Optional[Tuple[CustomSoftwareAction, ...]] = None

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _find_graphical_askpass() -> Optional[str]:
        for cmd in GRAPHICAL_ASKPASS:
            path = shutil.which(cmd)

            if path:
                return path

    def _sudo_env(self, root_password: Optional[str]) -> dict:
        """ scramjet calls 'sudo' for rpm-ostree layers (--system): it asks through SUDO_ASKPASS """
        askpass = self._find_graphical_askpass()
        env = {'SUDO_ASKPASS': askpass or ASKPASS_SCRIPT}

        if not askpass and root_password is not None:
            env[ASKPASS_PASSWORD_VAR] = root_password

        return env

    def _update_reasons(self, name: str, meta: dict, host: Dict[str, str], level: str,
                        commits: int) -> List[str]:
        reasons = [self.i18n['scramjet.update.abi'].format(pkg=pkg, old=old, new=new)
                   for pkg, old, new in scramjet.abi_changes(meta, host, level)]

        if commits:
            reasons.append(self.i18n['scramjet.update.commits'].format(commits))

        return reasons

    def _read_installed(self, online: bool) -> List[ScramjetPackage]:
        installed = scramjet.read_installed()

        if not installed:
            return []

        level = scramjet.read_config().get('ABI_LEVEL') or 'minor'
        host = scramjet.host_versions({lib for meta in installed.values() for lib in meta['abi']})
        commits = {}

        if online:  # 'git fetch' of each source tree, like 'scramjet upgrade'
            with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as executor:
                commits = dict(zip(installed, executor.map(scramjet.upstream_commits, installed)))

        pkgs = []
        for name, meta in installed.items():
            recipe = scramjet.read_recipe_vars(meta.get('recipe'))
            reasons = self._update_reasons(name, meta, host, level, commits.get(name, 0))

            if commits.get(name):
                latest = self.i18n['scramjet.version.commits'].format(commits[name])
            elif reasons:
                latest = self.i18n['scramjet.version.rebuild']
            else:
                latest = None

            pkgs.append(ScramjetPackage(name=name, description=recipe.get('pkgdesc'), installed=True,
                                        commit=meta.get('commit'), mode=meta.get('mode'), kind=meta.get('kind'),
                                        installed_at=meta.get('installed'), recipe=meta.get('recipe'),
                                        update=bool(reasons), update_reasons=reasons, latest_version=latest))

        return pkgs

    def _explain_failure(self, output: str, watcher: ProcessWatcher):
        if HOST_DEPS_PHRASE in output:
            body = self.i18n['scramjet.error.host_deps']
        elif any(p in output for p in ALIGNMENT_PHRASES):
            body = self.i18n['scramjet.error.alignment']
        else:
            return

        watcher.show_message(title=self.i18n['error'].capitalize(), body=body, type_=MessageType.ERROR)

    # ------------------------------------------------------------------ SoftwareManager
    def search(self, words: str, disk_loader: Optional[DiskCacheLoader], limit: int = -1, is_url: bool = False) -> SearchResult:
        if is_url:
            return SearchResult.empty()

        installed = {}
        for pkg in self._read_installed(online=False):
            installed[pkg.name] = pkg

            if pkg.recipe:  # the recipe file can be named differently (better-blur-dx -> kwin-effects-better-blur-dx)
                installed.setdefault(scramjet.recipe_base(pkg.recipe), pkg)

        res = SearchResult([], [], 0)

        for name, description in scramjet.search(words):
            if name in installed:
                if installed[name] not in res.installed:
                    res.installed.append(installed[name])
            else:
                res.new.append(ScramjetPackage(name=name, description=description))

        if limit > 0:
            res.new = res.new[:limit]

        res.update_total()
        return res

    def read_installed(self, disk_loader: Optional[DiskCacheLoader], limit: int = -1, only_apps: bool = False,
                       pkg_types: Optional[Set[Type[SoftwarePackage]]] = None, internet_available: bool = None) -> SearchResult:
        pkgs = self._read_installed(online=internet_available is not False)
        return SearchResult(pkgs, None, len(pkgs))

    def downgrade(self, pkg: ScramjetPackage, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        return False

    def upgrade(self, requirements: UpgradeRequirements, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        handler = ProcessHandler(watcher)
        reboot = False

        for req in requirements.to_upgrade or ():
            watcher.change_substatus(self.i18n['scramjet.building'].format(bold(req.pkg.name)))
            success, output = handler.handle_simple(scramjet.upgrade(req.pkg.name, self._sudo_env(root_password)))

            if not success:
                self._explain_failure(output, watcher)
                return False

            reboot = reboot or req.pkg.mode == 'system'

        if reboot:
            watcher.request_reboot(self.i18n['scramjet.reboot.required'])

        return True

    def _ask_options(self, pkg: ScramjetPackage, watcher: ProcessWatcher) -> Optional[Tuple[bool, Optional[str]]]:
        """
        :return: (True for an rpm-ostree layer / False for ~/.local, the variant to build), None when cancelled
        """
        info = scramjet.info(pkg.name)
        self_installed = (info.get('kind') or 'build') in scramjet.SELF_INSTALLED_KINDS  # no layer for them
        variants = scramjet.parse_variants(info.get('variants'))
        components = []

        if not self_installed:
            options = [InputOption(label=self.i18n['scramjet.mode.user'], value='user',
                                   tooltip=self.i18n['scramjet.mode.user.tip']),
                       InputOption(label=self.i18n['scramjet.mode.system'], value='system',
                                   tooltip=self.i18n['scramjet.mode.system.tip'])]
            mode_select = SingleSelectComponent(type_=SelectViewType.RADIO, options=options,
                                                default_option=options[0], label='', id_='mode')
            components.append(mode_select)

        if len(variants) > 1:
            var_options = [InputOption(label=v, value=v) for v in variants]
            default = next((o for o in var_options if o.value == 'default'), var_options[0])
            components.append(SingleSelectComponent(type_=SelectViewType.COMBO, options=var_options,
                                                    default_option=default, label=self.i18n['scramjet.variant'],
                                                    id_='variant'))

        if not components:
            return False, None

        body = self.i18n['scramjet.mode.body' if not self_installed else 'scramjet.variant.body'].format(bold(pkg.name))

        if not watcher.request_confirmation(title=self.i18n['scramjet.mode.title'], body=body, components=components,
                                            confirmation_label=self.i18n['proceed'].capitalize(),
                                            deny_label=self.i18n['cancel'].capitalize()):
            return None

        selected = {c.id: c.get_selected() for c in components}
        variant = selected.get('variant')
        return selected.get('mode') == 'system', (variant if variant and variant != 'default' else None)

    def install(self, pkg: ScramjetPackage, root_password: Optional[str], disk_loader: Optional[DiskCacheLoader],
                watcher: ProcessWatcher) -> TransactionResult:
        options = self._ask_options(pkg, watcher)

        if options is None:
            watcher.print('Aborted by the user')
            return TransactionResult.fail()

        system, variant = options

        watcher.change_substatus(self.i18n['scramjet.building'].format(bold(pkg.name)))
        success, output = ProcessHandler(watcher).handle_simple(scramjet.install(pkg.name, system,
                                                                                 self._sudo_env(root_password),
                                                                                 variant))

        if not success:
            self._explain_failure(output, watcher)
            return TransactionResult.fail()

        installed = next((p for p in self._read_installed(online=False) if p.name == pkg.name), None)

        if system:
            watcher.request_reboot(self.i18n['scramjet.reboot.required'])

        return TransactionResult(success=True, installed=[installed or pkg], removed=[])

    def uninstall(self, pkg: ScramjetPackage, root_password: Optional[str], watcher: ProcessWatcher,
                  disk_loader: Optional[DiskCacheLoader]) -> TransactionResult:
        if not ProcessHandler(watcher).handle_simple(scramjet.remove(pkg.name, self._sudo_env(root_password)))[0]:
            return TransactionResult.fail()

        if pkg.mode == 'system':
            watcher.request_reboot(self.i18n['scramjet.reboot.required'])

        return TransactionResult(success=True, installed=None, removed=[pkg])

    def get_managed_types(self) -> Set[Type[SoftwarePackage]]:
        return {ScramjetPackage}

    def get_info(self, pkg: ScramjetPackage) -> dict:
        info = scramjet.info(pkg.name) or {'name': pkg.name, 'description': pkg.description}
        info.pop('installed', None)

        if pkg.installed:
            info['mode'] = self.i18n[f'scramjet.mode.{pkg.mode}'] if pkg.mode in ('user', 'system') else pkg.mode
            info['commit'] = pkg.commit
            info['installed_at'] = (pkg.installed_at or '').replace('T', ' ')[:16] or None

            if pkg.update_reasons:
                info['update'] = '; '.join(pkg.update_reasons)

        return info

    def get_history(self, pkg: ScramjetPackage) -> PackageHistory:
        raise Exception(f"'get_history' is not supported by {pkg.__class__.__name__}")

    def is_enabled(self) -> bool:
        return self.enabled

    def set_enabled(self, enabled: bool):
        self.enabled = enabled

    def can_work(self) -> Tuple[bool, Optional[str]]:
        if scramjet.get_path():
            return True, None

        return False, self.i18n['missing_dep'].format(dep=bold('scramjet'))

    def requires_root(self, action: SoftwareAction, pkg: Optional[ScramjetPackage]) -> bool:
        # only rpm-ostree layers need sudo: a graphical askpass asks for the password then
        return False

    def prepare(self, task_manager: Optional[TaskManager], root_password: Optional[str], internet_available: Optional[bool]):
        pass

    def list_updates(self, internet_available: bool) -> List[PackageUpdate]:
        return [PackageUpdate(pkg_id=p.id, version=p.latest_version, pkg_type=p.get_type(), name=p.name)
                for p in self._read_installed(online=bool(internet_available)) if p.update]

    def list_warnings(self, internet_available: bool) -> Optional[List[str]]:
        pass

    def is_default_enabled(self) -> bool:
        return True

    def launch(self, pkg: ScramjetPackage):
        pass

    # ------------------------------------------------------------------ custom actions
    def update_recipes(self, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        return ProcessHandler(watcher).handle_simple(scramjet.update_recipes())[0]

    def check_alignment(self, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        return ProcessHandler(watcher).handle_simple(scramjet.check_alignment())[0]

    def gen_custom_actions(self) -> Generator[CustomSoftwareAction, None, None]:
        if self._custom_actions is None:
            self._custom_actions = (
                CustomSoftwareAction(i18n_label_key='scramjet.action.update_recipes',
                                     i18n_status_key='scramjet.action.update_recipes.status',
                                     i18n_description_key='scramjet.action.update_recipes.desc',
                                     manager=self, manager_method='update_recipes', icon_path=get_icon_path(),
                                     requires_root=False, requires_internet=True, requires_confirmation=False),
                CustomSoftwareAction(i18n_label_key='scramjet.action.check',
                                     i18n_status_key='scramjet.action.check.status',
                                     i18n_description_key='scramjet.action.check.desc',
                                     manager=self, manager_method='check_alignment', icon_path=get_icon_path(),
                                     requires_root=False, refresh=False, requires_confirmation=False))

        yield from self._custom_actions
