"""
Actions shared by the Flatpak and AppImage gems (like EasyFlatpak's): export / import the installed applications,
install a local file (.flatpak, .flatpakref, .AppImage, and .rpm with rpm-ostree), add a Flatpak repository
(.flatpakrepo) and install from a GitHub release and install from a GitHub release.
They are listed in the custom actions menu by GenericSoftwareManager.
"""
import configparser
import json
import os
import re
import tempfile
from datetime import datetime
from typing import Optional, List, Tuple, Generator

from bauh.api.abstract.handler import ProcessWatcher
from bauh.api.abstract.model import CustomSoftwareAction
from bauh.api.abstract.view import FileChooserComponent, MessageType, InputOption, MultipleSelectComponent, \
    TextInputComponent, SingleSelectComponent, SelectViewType, FormComponent
from bauh.commons import github_repos
from bauh.commons.html import bold
from bauh.commons.system import ProcessHandler, SimpleProcess
from bauh.view.util import resource

EXPORT_FORMAT = 'bauh-apps'
EXPORT_VERSION = 1
FLATPAK_FILES = ('.flatpak', '.flatpakref')
FLATPAK_REPO_FILE = '.flatpakrepo'
OPENABLE_FILES = ('.appimage', '.flatpak', '.flatpakref', '.flatpakrepo', '.rpm')
APPIMAGE_FILE = '.appimage'
RPM_FILE = '.rpm'


def read_flatpak_file(path: str, section: str) -> dict:
    """ the keys of a .flatpakref ('Flatpak Ref') or .flatpakrepo ('Flatpak Repo') file """
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str

    try:
        parser.read(path, encoding='utf-8')
    except (configparser.Error, UnicodeDecodeError):
        return {}

    return dict(parser[section]) if parser.has_section(section) else {}


def path_from_arg(arg: Optional[str]) -> Optional[str]:
    """ a path from a command line argument that may be a 'file://' URI """
    if not arg:
        return None

    if arg.startswith('file://'):
        from urllib.parse import unquote, urlparse
        return unquote(urlparse(arg).path)

    return os.path.abspath(os.path.expanduser(arg))


def repo_name(path: str, data: dict) -> str:
    """ the remote name for a .flatpakrepo: from the file name ('flathub-beta.flatpakrepo' -> 'flathub-beta') """
    stem = os.path.basename(path).rsplit('.', 1)[0]
    name = re.sub(r'[^A-Za-z0-9_-]+', '-', stem).strip('-').lower()
    return name or re.sub(r'[^A-Za-z0-9_-]+', '-', data.get('Title', 'repo')).strip('-').lower() or 'repo'


def gen_export(flatpaks: List[dict], appimages: List[dict]) -> dict:
    return {'format': EXPORT_FORMAT, 'version': EXPORT_VERSION, 'exported': datetime.now().isoformat(timespec='seconds'),
            'flatpak': flatpaks, 'appimage': appimages}


def read_export(content: str) -> Optional[dict]:
    try:
        data = json.loads(content)
    except ValueError:
        return None

    if not isinstance(data, dict) or data.get('format') != EXPORT_FORMAT:
        return None

    return {'flatpak': [f for f in data.get('flatpak') or () if isinstance(f, dict) and f.get('id')],
            'appimage': [a for a in data.get('appimage') or () if isinstance(a, dict) and a.get('name')]}


class PortableActions:
    """ the 'manager' of the shared actions: it uses the Flatpak and AppImage gems when they are enabled """

    def __init__(self, generic_manager):
        self.generic = generic_manager
        self.i18n = generic_manager.i18n
        self.logger = generic_manager.logger
        self._actions: Optional[Tuple[CustomSoftwareAction, ...]] = None
        self.opened_file: Optional[str] = None
        self.pending_github: Optional[Tuple[str, str]] = None  # (owner/repo, kind) to install

    # ------------------------------------------------------------------ helpers
    def _manager(self, gem: str):
        for man in self.generic.managers:
            if man.__module__.startswith(f'bauh.gems.{gem}.') and man.is_enabled() and self.generic._can_work(man):
                return man

    def is_available(self) -> bool:
        return bool(self._manager('flatpak') or self._manager('appimage') or self._manager('ostree'))

    def _flatpak_level(self) -> str:
        man = self._manager('flatpak')
        level = None

        if man:
            try:
                level = man.configman.get_config().get('installation_level')
            except Exception:
                pass

        return level if level in ('user', 'system') else 'user'

    def _show(self, watcher: ProcessWatcher, body: str, type_: MessageType = MessageType.INFO):
        title = self.i18n['error' if type_ == MessageType.ERROR else 'success'].capitalize()
        watcher.show_message(title=title, body=body, type_=type_)

    def _install_file(self, path: str, root_password: Optional[str], watcher: ProcessWatcher,
                      name: Optional[str] = None) -> bool:
        lower = path.lower()

        if lower.endswith(APPIMAGE_FILE):
            man = self._manager('appimage')

            if not man:
                self._show(watcher, self.i18n['portable.error.gem_disabled'].format(bold('AppImage')), MessageType.ERROR)
                return False

            return man.install_file(root_password=root_password, watcher=watcher, file_path=path, name=name)

        if lower.endswith(FLATPAK_FILES):
            if not self._manager('flatpak'):
                self._show(watcher, self.i18n['portable.error.gem_disabled'].format(bold('Flatpak')), MessageType.ERROR)
                return False

            proc = SimpleProcess(['flatpak', 'install', '-y', f'--{self._flatpak_level()}', path])
            return ProcessHandler(watcher).handle_simple(proc)[0]

        if lower.endswith(FLATPAK_REPO_FILE):
            return self._add_flatpak_repo(path, watcher)

        if lower.endswith(RPM_FILE):
            man = self._manager('ostree')

            if not man:
                self._show(watcher, self.i18n['portable.error.gem_disabled'].format(bold('RPM-ostree')), MessageType.ERROR)
                return False

            return man.install_rpm_file(path, watcher)

        self._show(watcher, self.i18n['portable.error.file_type'], MessageType.ERROR)
        return False

    def _add_flatpak_repo(self, path: str, watcher: ProcessWatcher) -> bool:
        if not self._manager('flatpak'):
            self._show(watcher, self.i18n['portable.error.gem_disabled'].format(bold('Flatpak')), MessageType.ERROR)
            return False

        name = repo_name(path, read_flatpak_file(path, 'Flatpak Repo'))
        proc = SimpleProcess(['flatpak', 'remote-add', '--if-not-exists', f'--{self._flatpak_level()}', '--from', name, path])

        if not ProcessHandler(watcher).handle_simple(proc)[0]:
            return False

        self._show(watcher, self.i18n['portable.repo.added'].format(bold(name)))
        return True

    # ------------------------------------------------------------------ a file opened with bauh
    def _confirm_file(self, path: str, watcher: ProcessWatcher) -> bool:
        """ what the file installs, before doing it (AppImages have their own form) """
        lower, file_name = path.lower(), os.path.basename(path)

        if lower.endswith(APPIMAGE_FILE):
            return True

        if lower.endswith(FLATPAK_REPO_FILE):
            data = read_flatpak_file(path, 'Flatpak Repo')
            title, body = self.i18n['portable.repo'], self.i18n['portable.repo.body'].format(
                name=bold(data.get('Title') or repo_name(path, data)), url=data.get('Url') or '?')
        else:
            data = read_flatpak_file(path, 'Flatpak Ref') if lower.endswith('.flatpakref') else {}
            what = data.get('Title') or data.get('Name') or file_name
            title, body = self.i18n['portable.local'], self.i18n['portable.open.body'].format(bold(what))

            if data.get('Name') and data.get('Name') != what:
                body += f"<br/><br/>{data['Name']}"

        return watcher.request_confirmation(title=title, body=f'<p>{body}</p>',
                                            confirmation_label=self.i18n['proceed'].capitalize(),
                                            deny_label=self.i18n['cancel'].capitalize())

    def install_opened_file(self, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        path, self.opened_file = self.opened_file, None

        if not path or not os.path.isfile(path):
            self._show(watcher, self.i18n['portable.error.not_found'].format(bold(path or '?')), MessageType.ERROR)
            return False

        if not path.lower().endswith(OPENABLE_FILES):
            self._show(watcher, self.i18n['portable.error.file_type'], MessageType.ERROR)
            return False

        return self._confirm_file(path, watcher) and self._install_file(path, root_password, watcher)

    def open_file_action(self, path: str) -> CustomSoftwareAction:
        """ the action that installs a file bauh was started with (e.g. 'Open with' in the file manager) """
        self.opened_file = path
        return CustomSoftwareAction(i18n_label_key='portable.local', i18n_status_key='portable.local.status',
                                    i18n_description_key='portable.local.desc', manager=self,
                                    manager_method='install_opened_file',
                                    icon_path=resource.get_path('img/portable_local.svg'), requires_root=False,
                                    requires_internet=False, refresh=True, requires_confirmation=False)

    # ------------------------------------------------------------------ export / import
    def _installed_flatpaks(self) -> List[dict]:
        if not self._manager('flatpak'):
            return []

        from bauh.gems.flatpak import flatpak
        apps = flatpak.list_installed(flatpak.get_version()) or []
        return [{'id': a['id'], 'name': a.get('name'), 'origin': a.get('origin'), 'installation': a.get('installation'),
                 'branch': a.get('branch')} for a in apps if not a.get('runtime')]

    def _installed_appimages(self) -> List[dict]:
        man = self._manager('appimage')

        if not man:
            return []

        res = man.read_installed(disk_loader=None, internet_available=False)
        return [{'name': p.name, 'repository': p.repository, 'url': getattr(p, 'url_download', None),
                 'version': p.version} for p in res.installed]

    def export_apps(self, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        folder = FileChooserComponent(label=self.i18n['portable.export.folder'], directory=True,
                                      search_path=os.path.expanduser('~'), file_path=os.path.expanduser('~'),
                                      max_width=400)

        if not watcher.request_confirmation(title=self.i18n['portable.export'], body=self.i18n['portable.export.body'],
                                            components=[FormComponent([folder], spaces=False)],
                                            confirmation_label=self.i18n['portable.export.confirm'],
                                            deny_label=self.i18n['cancel'].capitalize()):
            return False

        target_dir = folder.file_path if folder.file_path and os.path.isdir(folder.file_path) else os.path.expanduser('~')
        data = gen_export(self._installed_flatpaks(), self._installed_appimages())
        path = os.path.join(target_dir, f"bauh-apps-{datetime.now():%Y-%m-%d}.json")

        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except OSError as e:
            self._show(watcher, self.i18n['portable.error.write'].format(e.strerror or str(e)), MessageType.ERROR)
            return False

        self._show(watcher, self.i18n['portable.export.done'].format(flatpak=len(data['flatpak']),
                                                                     appimage=len(data['appimage']),
                                                                     path=bold(path)))
        return True

    def import_apps(self, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        file_chooser = FileChooserComponent(label=self.i18n['file'].capitalize(), allowed_extensions={'json'},
                                            search_path=os.path.expanduser('~'), max_width=400)

        if not watcher.request_confirmation(title=self.i18n['portable.import'], body=self.i18n['portable.import.body'],
                                            components=[FormComponent([file_chooser], spaces=False)],
                                            confirmation_label=self.i18n['proceed'].capitalize(),
                                            deny_label=self.i18n['cancel'].capitalize()):
            return False

        try:
            with open(file_chooser.file_path or '', encoding='utf-8') as f:
                data = read_export(f.read())
        except OSError:
            data = None

        if not data:
            self._show(watcher, self.i18n['portable.error.import_file'], MessageType.ERROR)
            return False

        installed_flatpaks = {a['id'] for a in self._installed_flatpaks()}
        installed_appimages = {a['name'].lower() for a in self._installed_appimages()}
        missing: List[Tuple[str, dict]] = []  # option values are indexes: InputOption values must be hashable

        if self._manager('flatpak'):
            missing.extend(('flatpak', a) for a in data['flatpak'] if a['id'] not in installed_flatpaks)

        if self._manager('appimage'):
            missing.extend(('appimage', a) for a in data['appimage'] if a['name'].lower() not in installed_appimages)

        options = []
        for idx, (kind, app) in enumerate(missing):
            if kind == 'flatpak':
                label, tip = f"Flatpak · {app.get('name') or app['id']} ({app.get('origin') or '?'})", app['id']
            else:
                label, tip = f"AppImage · {app['name']}", app.get('repository') or app.get('url')

            options.append(InputOption(label=label, value=str(idx), tooltip=tip))

        if not options:
            self._show(watcher, self.i18n['portable.import.nothing'])
            return True

        select = MultipleSelectComponent(label='', options=options, default_options=set(options), max_height=320)

        if not watcher.request_confirmation(title=self.i18n['portable.import'],
                                            body=self.i18n['portable.import.choose'].format(len(options)),
                                            components=[select],
                                            confirmation_label=self.i18n['install'].capitalize(),
                                            deny_label=self.i18n['cancel'].capitalize()):
            return False

        failed = []
        for kind, app in (missing[int(i)] for i in select.get_selected_values()):
            name = app.get('name') or app.get('id')
            watcher.change_substatus(self.i18n['portable.import.installing'].format(bold(name)))

            if kind == 'flatpak':
                ok = self._import_flatpak(app, watcher)
            else:
                ok = self._import_appimage(app, root_password, watcher)

            if not ok:
                failed.append(name)

        if failed:
            self._show(watcher, self.i18n['portable.import.failed'].format(', '.join(bold(f) for f in failed)),
                       MessageType.WARNING)

        return not failed

    def _import_flatpak(self, app: dict, watcher: ProcessWatcher) -> bool:
        level = app.get('installation') if app.get('installation') in ('user', 'system') else self._flatpak_level()
        cmd = ['flatpak', 'install', '-y', f'--{level}']

        if app.get('origin'):
            cmd.append(app['origin'])

        cmd.append(app['id'])
        return ProcessHandler(watcher).handle_simple(SimpleProcess(cmd))[0]

    def _import_appimage(self, app: dict, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        man = self._manager('appimage')

        try:  # bauh's AppImage catalog first: it keeps the application updatable
            found = man.search(words=app['name'], disk_loader=None, limit=-1, is_url=False)
            pkg = next((p for p in found.new if p.name.lower() == app['name'].lower()), None)
        except Exception:
            self.logger.exception(f"Could not search the AppImage '{app['name']}'")
            pkg = None

        if pkg:
            return man.install(pkg=pkg, root_password=root_password, disk_loader=None, watcher=watcher).success

        if app.get('url'):  # imported manually: downloaded again from where it came from
            path = self._download(app['url'], watcher)
            return bool(path) and self._install_file(path, root_password, watcher, name=app['name'])

        watcher.print(f"AppImage '{app['name']}' not found in the catalog and without a download URL")
        return False

    # ------------------------------------------------------------------ local file / GitHub
    def install_local(self, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        downloads = os.path.expanduser('~/Downloads')
        file_chooser = FileChooserComponent(label=self.i18n['file'].capitalize(),
                                            allowed_extensions={'flatpak', 'flatpakref', 'flatpakrepo', 'AppImage', 'appimage', 'rpm'},
                                            search_path=downloads if os.path.isdir(downloads) else os.path.expanduser('~'),
                                            max_width=400)

        if not watcher.request_confirmation(title=self.i18n['portable.local'], body=self.i18n['portable.local.body'],
                                            components=[FormComponent([file_chooser], spaces=False)],
                                            confirmation_label=self.i18n['proceed'].capitalize(),
                                            deny_label=self.i18n['cancel'].capitalize()):
            return False

        if not file_chooser.file_path or not os.path.isfile(file_chooser.file_path):
            self._show(watcher, self.i18n['portable.error.file_type'], MessageType.ERROR)
            return False

        return self._install_file(file_chooser.file_path, root_password, watcher)

    def _download(self, url: str, watcher: ProcessWatcher) -> Optional[str]:
        target_dir = tempfile.mkdtemp(prefix='bauh-download-')
        path = os.path.join(target_dir, url.split('/')[-1].split('?')[0] or 'download')

        if self.generic.context.file_downloader.download(file_url=url, watcher=watcher, output_path=path,
                                                         cwd=target_dir):
            return path

    def github_action(self, repo: str, kind: str) -> CustomSoftwareAction:
        """ the action that installs the package of a GitHub repository added in the settings ('appimage' | 'flatpak') """
        self.pending_github = (repo, kind)
        return CustomSoftwareAction(i18n_label_key='portable.github', i18n_status_key='portable.github.status',
                                    i18n_description_key='portable.github.desc', manager=self,
                                    manager_method='install_pending_github',
                                    icon_path=resource.get_path('img/portable_github.svg'), requires_root=False,
                                    requires_internet=True, refresh=True, requires_confirmation=False)

    def install_pending_github(self, root_password: Optional[str], watcher: ProcessWatcher) -> bool:
        if not self.pending_github:
            return False

        (repo, kind), self.pending_github = self.pending_github, None
        gem = 'AppImage' if kind == 'appimage' else 'Flatpak'

        if not self._manager(kind):
            self._show(watcher, self.i18n['portable.error.gem_disabled'].format(bold(gem)), MessageType.ERROR)
            return False

        watcher.change_substatus(self.i18n['portable.github.reading'].format(bold(repo)))

        try:
            tag, assets = github_repos.releases(repo, self.generic.context.http_client, use_cache=False)
        except Exception:
            self.logger.exception(f"Could not read the releases of {repo}")
            tag, assets = None, []

        assets = [a for a in assets if github_repos.is_asset_of(kind, a.get('name', ''))]

        if not assets:
            self._show(watcher, f"{self.i18n['portable.github.no_assets'].format(bold(repo))} ({gem})",
                       MessageType.ERROR)
            return False

        options = [InputOption(label=f"{a['name']}  ·  {a.get('size', 0) / 1_000_000:.1f} MB", value=str(i),
                               tooltip=a.get('browser_download_url')) for i, a in enumerate(assets)]
        select = SingleSelectComponent(type_=SelectViewType.RADIO, label='', options=options,
                                       default_option=options[0])

        if not watcher.request_confirmation(title=self.i18n['portable.github'],
                                            body=self.i18n['portable.github.choose'].format(bold(repo),
                                                                                             bold(tag or '?')),
                                            components=[select],
                                            confirmation_label=self.i18n['install'].capitalize(),
                                            deny_label=self.i18n['cancel'].capitalize()):
            return False

        asset = assets[int(select.get_selected())]
        path = self._download(asset['browser_download_url'], watcher)

        if not path:
            return False

        # the package installed is the new one in the list (its name is chosen in the AppImage form)
        before = self._installed_names(kind)

        if not self._install_file(path, root_password, watcher, name=repo.split('/')[-1]):
            return False

        new = [n for n in self._installed_names(kind) if n not in before]
        github_repos.installed(repo, kind, package=new[0] if new else None, tag=tag, asset=asset['name'])
        return True

    def _installed_names(self, kind: str) -> List[str]:
        """ the AppImage names / the Flatpak app ids installed """
        if kind == 'appimage':
            return [a['name'] for a in self._installed_appimages()]

        return [a['id'] for a in self._installed_flatpaks()]

    # ------------------------------------------------------------------ actions
    def gen_custom_actions(self) -> Generator[CustomSoftwareAction, None, None]:
        if not self.is_available():
            return

        if self._actions is None:
            def action(key: str, method: str, icon: str, internet: bool = False, refresh: bool = True):
                return CustomSoftwareAction(i18n_label_key=f'portable.{key}', i18n_status_key=f'portable.{key}.status',
                                            i18n_description_key=f'portable.{key}.desc', manager=self,
                                            manager_method=method, icon_path=resource.get_path(f'img/{icon}.svg'),
                                            requires_root=False, requires_internet=internet, refresh=refresh,
                                            requires_confirmation=False)

            self._actions = (action('import', 'import_apps', 'portable_import', internet=True),
                             action('export', 'export_apps', 'portable_export', refresh=False),
                             action('local', 'install_local', 'portable_local'))
            # GitHub: the repositories are added in the settings (AppImage and Flatpak tabs), see github_action

        yield from self._actions
