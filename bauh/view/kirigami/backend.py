"""
What the Kirigami pages use: the package lists and the actions on them, over bauh's GenericSoftwareManager.
The work runs in the same threads the Qt widgets interface uses (bauh.view.qt.thread): they only emit signals.
"""
import logging
import os
from datetime import datetime
import traceback
from collections.abc import Iterable
from threading import Thread
from typing import Optional, List

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot, pyqtProperty, QUrl
from PyQt6.QtWidgets import QApplication

from bauh.api.abstract.handler import TaskManager
from bauh.manage import Core
from bauh.view.kirigami.instance import TRAY, send
from bauh.view.kirigami.models import PackageModel, icon_source, gem_label
from bauh.view.qt.thread import RefreshApps, SearchPackages, ShowPackageInfo, LaunchPackage, NotifyPackagesReady, \
    ShowScreenshots
from bauh.view.kirigami import catalog
from bauh.view.kirigami.threads import InstallBundle
from bauh.view.kirigami.watcher import ActionWatcher, plain
from bauh.view.qt.thread import InstallPackage, UninstallPackage, UpgradeSelected, CustomAction
from bauh.api.abstract.controller import SoftwareAction
from bauh.api import user
from bauh.view.qt.view_model import PackageView, PackageViewStatus
from bauh.view.qt import dux_layout
from bauh.view.util import resource
from bauh.gems.scramjet import get_icon_path as scramjet_icon_path

INFO_IGNORED = {'name', '__app__'}
NOT_PACKAGE_TYPES = {'ujust'}  # 'ujust update' updates the whole system: not a type to filter packages by


class PrepareTasks(QObject, TaskManager):
    """ the preparation tasks of the gems (database updates...): shown in the bar at the bottom """
    changed = pyqtSignal(str, float)

    def __init__(self):
        super(PrepareTasks, self).__init__()
        self.tasks = {}  # id -> [label, progress]

    def _emit(self):
        running = [t for t in self.tasks.values() if t[1] < 100]

        if running:
            label, progress = running[0]
            self.changed.emit(label if len(running) == 1 else f'{label} (+{len(running) - 1})',
                              sum(t[1] for t in self.tasks.values()) / len(self.tasks))

    def register_task(self, id_: str, label: str, icon_path: str):
        self.tasks[id_] = [label, 0.0]
        self._emit()

    def update_progress(self, task_id: str, progress: float, substatus: Optional[str]):
        if task_id in self.tasks:
            self.tasks[task_id][1] = progress
            self._emit()

    def finish_task(self, task_id: str):
        if task_id in self.tasks:
            self.tasks[task_id][1] = 100
            self._emit()


class Backend(QObject):
    busyChanged = pyqtSignal()
    countsChanged = pyqtSignal()
    searchingChanged = pyqtSignal()
    infoReady = pyqtSignal(str, 'QVariantList')  # package id (the 'pkgId' role), [{label, value}]
    screenshotsReady = pyqtSignal(str, 'QVariantList')  # package id, [url]
    checkingChanged = pyqtSignal()
    homeChanged = pyqtSignal()
    categoryChanged = pyqtSignal()
    _category_loaded = pyqtSignal(str, object)
    _home_loaded = pyqtSignal(str, object)
    message = pyqtSignal(str, str)  # title, body
    logChanged = pyqtSignal()
    actionFinished = pyqtSignal(str, bool)  # what (install, uninstall, upgrade, custom, bundle), success
    _prepared = pyqtSignal()

    def __init__(self, core: Core, logger: logging.Logger):
        super(Backend, self).__init__()
        self.core = core
        self.i18n = core.i18n
        self.manager = core.manager
        self.logger = logger

        self._installed = PackageModel(self.i18n, self)
        self._updates = PackageModel(self.i18n, self)
        self._results = PackageModel(self.i18n, self)
        self._home = PackageModel(self.i18n, self)
        self._category = PackageModel(self.i18n, self)
        self._category_key, self._category_loading, self._home_loading = '', False, False
        self._home_list = ''
        self._checking, self._checking_text = False, ''
        self._bundles = catalog.read_bundles()
        self._pending = {}  # thread -> the last request made while it was running
        self._busy, self._busy_text, self._progress = False, '', -1.0
        self._searching = False
        self._image_name = dux_layout.read_system_image_name() or 'StratoTanker'

        self.thread_refresh = RefreshApps(self.i18n, self.manager)
        self.thread_refresh.signal_finished.connect(self._on_refreshed)
        self.thread_search = SearchPackages(self.i18n, self.manager)
        self.thread_search.signal_finished.connect(self._on_searched)
        self.thread_info = ShowPackageInfo(self.i18n, self.manager)
        self.thread_info.signal_finished.connect(self._on_info)
        self.thread_launch = LaunchPackage(self.i18n, self.manager)
        self._home_loaded.connect(self._on_home)
        self.thread_screenshots = ShowScreenshots(self.i18n, self.manager)
        self.thread_screenshots.signal_finished.connect(self._on_screenshots)
        self._category_loaded.connect(self._on_category)
        # the data of some packages (icons, descriptions...) arrives after the list (cache, Flathub): rows updated then
        self._watchers = {}  # model -> NotifyPackagesReady

        # the actions: the same worker threads of the Qt interface, followed by the watcher (questions, output...)
        self._log = ''
        self.watcher = ActionWatcher()
        self.watcher.output.connect(self._append_log)
        self.watcher.status.connect(lambda text: self._set_busy(True, text, self._progress))
        self.watcher.progress.connect(lambda value: self._set_busy(True, self._busy_text, value))
        self.watcher.passwordRequested.connect(self._ask_password_for_action)
        self.thread_install = self._bind(InstallPackage(manager=self.manager, icon_cache=core.icon_cache, i18n=self.i18n),
                                         self._on_installed)
        self.thread_uninstall = self._bind(UninstallPackage(self.manager, core.icon_cache, self.i18n), self._on_uninstalled)
        self.thread_upgrade = self._bind(UpgradeSelected(manager=self.manager, i18n=self.i18n,
                                                         internet_checker=core.context.internet_checker,
                                                         parent_widget=None), self._on_upgraded)
        self.thread_custom = self._bind(CustomAction(manager=self.manager, i18n=self.i18n), self._on_custom_done)
        self.thread_bundle = self._bind(InstallBundle(self.i18n), self._on_bundle_done)
        self._custom_actions = None
        self._settings = None

        self.prepare_tasks = PrepareTasks()
        self.prepare_tasks.changed.connect(self._on_prepare_progress)
        self._prepared.connect(self.refresh)

    # ------------------------------------------------------------------ properties
    @pyqtProperty(QObject, constant=True)
    def installed(self):
        return self._installed

    @pyqtProperty(QObject, constant=True)
    def updates(self):
        return self._updates

    @pyqtProperty(QObject, constant=True)
    def results(self):
        return self._results

    @pyqtProperty(QObject, constant=True)
    def home(self):
        return self._home

    @pyqtProperty(QObject, constant=True)
    def category(self):
        return self._category

    @pyqtProperty(bool, notify=homeChanged)
    def homeLoading(self) -> bool:
        return self._home_loading

    @pyqtProperty(bool, notify=categoryChanged)
    def categoryLoading(self) -> bool:
        return self._category_loading

    @pyqtProperty(str, notify=categoryChanged)
    def categoryKey(self) -> str:
        return self._category_key

    @pyqtProperty('QVariantList', constant=True)
    def categories(self) -> List[dict]:
        return catalog.categories()

    @pyqtProperty('QVariantList', constant=True)
    def bundles(self) -> List[dict]:
        return self._bundles

    @pyqtProperty(bool, notify=checkingChanged)
    def checking(self) -> bool:
        """ the installed packages and their updates are being read (in the background) """
        return self._checking

    @pyqtProperty(str, notify=checkingChanged)
    def checkingText(self) -> str:
        return self._checking_text

    @pyqtProperty(str, constant=True)
    def imageName(self) -> str:
        return self._image_name

    @pyqtProperty(str, constant=True)
    def distroLogo(self) -> str:
        """ the same logo the Dux interface shows: a file URL, or an icon theme name """
        for path in dux_layout.distro_logo_sources():
            source = icon_source(path)

            if source:
                return source

        return 'distributor-logo'

    @pyqtProperty(bool, notify=busyChanged)
    def busy(self) -> bool:
        return self._busy

    @pyqtProperty(str, notify=busyChanged)
    def busyText(self) -> str:
        return self._busy_text

    @pyqtProperty(float, notify=busyChanged)
    def progress(self) -> float:
        """ 0..100, or -1 when unknown """
        return self._progress

    @pyqtProperty(bool, notify=searchingChanged)
    def searching(self) -> bool:
        return self._searching

    @pyqtProperty(int, notify=countsChanged)
    def installedCount(self) -> int:
        return self._installed.count

    @pyqtProperty(int, notify=countsChanged)
    def updatesCount(self) -> int:
        return self._updates.count

    @pyqtProperty('QVariantList', notify=countsChanged)
    def gems(self) -> List[dict]:
        """ the types of the installed packages, for the filter chips: [{key, label, icon}] """
        seen = {}

        for view in self._installed.pkgs:
            gem = view.model.gem_name

            if gem not in seen:
                seen[gem] = {'key': gem, 'label': gem_label(gem, self.i18n),
                             'icon': icon_source(view.model.get_type_icon_path())}

        return sorted(seen.values(), key=lambda g: g['label'].lower())

    @pyqtProperty('QVariantList', constant=True)
    def allGems(self) -> List[dict]:
        """ every package type that works on this system, for the type bars: [{key, label, icon}] """
        gems = {}

        for man in self.manager.managers:
            gem = man.__module__.split('.')[2]

            if gem not in gems and gem not in NOT_PACKAGE_TYPES and man.is_enabled() and self.manager._can_work(man):
                icon = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(catalog.__file__))), '..',
                                    'gems', gem, 'resources', 'img', f'{gem}.svg')
                gems[gem] = {'key': gem, 'label': gem_label(gem, self.i18n), 'icon': icon_source(os.path.normpath(icon))}

        return sorted(gems.values(), key=lambda g: g['label'].lower())

    @pyqtSlot(str, result=str)
    def duxIcon(self, name: str) -> str:
        """ the icons of the Bauh DuxDepot buttons ('update', 'installed'...), for the light or dark colors;
        'scramjet' is ScramJet's own """
        if name == 'scramjet':
            return icon_source(scramjet_icon_path())

        dark = QApplication.palette().window().color().lightness() < 128
        return icon_source(resource.get_path(f"style/{'darcula' if dark else 'light'}/img/{name}.svg"))

    @pyqtSlot(str, result=str)
    def gemLabel(self, gem: str) -> str:
        return gem_label(gem, self.i18n)

    @pyqtSlot(str, result=str)
    def tr(self, key: str) -> str:
        return self.i18n.get(key, key)

    # ------------------------------------------------------------------ state
    def _set_busy(self, busy: bool, text: str = '', progress: float = -1):
        self._busy, self._busy_text, self._progress = busy, text, progress
        self.busyChanged.emit()

    def _set_checking(self, checking: bool, text: str = ''):
        self._checking, self._checking_text = checking, text
        self.checkingChanged.emit()

    def _on_prepare_progress(self, label: str, progress: float):
        self._set_checking(True, label)

    # ------------------------------------------------------------------ slots
    @pyqtSlot()
    def start(self):
        """ in the background: the gems' preparation (database updates, checks...), then the installed packages
        and their updates. The Home is loaded meanwhile. """
        self._set_checking(True, 'Preparazione…')
        self.loadHome()

        def prepare():
            try:
                self.manager.prepare(task_manager=self.prepare_tasks, root_password=None, internet_available=None)
            except Exception:
                traceback.print_exc()

            self._prepared.emit()

        Thread(target=prepare, daemon=True).start()

    @pyqtSlot()
    def refresh(self):
        if not self.thread_refresh.isRunning():
            self._set_checking(True, 'Controllo degli aggiornamenti…')
            self.thread_refresh.start()

    def _on_refreshed(self, res: dict):
        views = [PackageView(p, self.i18n) for p in (res or {}).get('installed') or ()]
        views.sort(key=lambda v: (v.model.name or '').lower())

        for idx, view in enumerate(views):
            view.table_index = idx

        self._show(self._installed, views)
        self._updates.set_packages([v for v in views if v.model.update and not v.model.is_update_ignored()])
        self.countsChanged.emit()
        self._set_checking(False)
        self._sync_installed()

    def _show(self, model: PackageModel, views: List[PackageView]):
        """ the views in the model; the ones whose data is still loading are updated when it arrives """
        watcher = self._watchers.get(model)

        if watcher is None:
            watcher = NotifyPackagesReady()
            watcher.signal_changed.connect(lambda idx, m=model: self._on_package_ready(m, idx))
            self._watchers[model] = watcher
        elif watcher.isRunning():
            watcher.stop_working()
            watcher.wait()

        for idx, view in enumerate(views):
            view.table_index = idx

        model.set_packages(views)
        loading = [v for v in views if v.status == PackageViewStatus.LOADING]

        if loading:
            watcher.pkgs = loading
            watcher.start()

    def _on_package_ready(self, model: PackageModel, idx: int):
        model.refresh_row(idx)
        view = model.view(idx)

        if model is self._installed and view in self._updates.pkgs:
            self._updates.refresh_row(self._updates.pkgs.index(view))

    @pyqtSlot(str)
    def search(self, words: str):
        words = (words or '').strip()

        if not words:
            self._results.set_packages([])
            return

        if self.thread_search.isRunning():  # the last words are searched when it finishes
            self._pending_search = words
            return

        self._pending_search = None
        self._searching = True
        self.searchingChanged.emit()
        self.thread_search.word = words
        self.thread_search.start()

    def _on_searched(self, res: dict):
        self._show(self._results, [PackageView(p, self.i18n) for p in (res or {}).get('pkgs_found') or ()])
        self._searching = False
        self.searchingChanged.emit()

        if (res or {}).get('error'):
            self.message.emit(self.i18n['warning'].capitalize(), self.i18n[res['error']])

        if getattr(self, '_pending_search', None):
            self.search(self._pending_search)

    def _model(self, name: str) -> Optional[PackageModel]:
        return {'installed': self._installed, 'updates': self._updates, 'results': self._results, 'home': self._home,
                'category': self._category}.get(name)

    def _working(self, *gems: str) -> list:
        """ the enabled managers of these gems that can work on this system """
        return [m for m in self.manager.managers if m.__module__.split('.')[2] in gems and m.is_enabled()
                and self.manager._can_work(m)]

    def _start(self, thread, attr: str, value):
        """ starts a single-instance worker, or keeps the request for when it finishes """
        if thread.isRunning():
            self._pending[thread] = (attr, value)
        else:
            setattr(thread, attr, value)
            thread.start()

    def _next(self, thread):
        if thread in self._pending:
            attr, value = self._pending.pop(thread)
            thread.wait()
            setattr(thread, attr, value)
            thread.start()

    # ------------------------------------------------------------------ Home / Categories
    @pyqtProperty('QVariantList', constant=True)
    def homeLists(self) -> List[dict]:
        return catalog.home_lists()

    @pyqtProperty(str, notify=homeChanged)
    def homeList(self) -> str:
        return self._home_list

    @pyqtSlot()
    @pyqtSlot(str)
    def loadHome(self, key: str = ''):
        """ a Flathub collection ('recently-added' first) in the Home """
        key = key or self._home_list or catalog.HOME_LISTS[0]['key']
        self._home_list, self._home_loading = key, True
        self.homeChanged.emit()
        installed_ids = [v.model.id for v in self._installed.pkgs]

        def load():
            try:
                pkgs = catalog.flathub_collection(self.core.http_client, key, installed_ids, self.i18n)
            except Exception:
                traceback.print_exc()
                pkgs = []

            self._home_loaded.emit(key, pkgs)

        Thread(target=load, daemon=True).start()

    def _on_home(self, key: str, pkgs: list):
        if key == self._home_list:
            self._show(self._home, [PackageView(p, self.i18n) for p in pkgs])
            self._home_loading = False
            self.homeChanged.emit()

    @pyqtSlot(str)
    def loadCategory(self, key: str):
        self._category_key, self._category_loading = key, True
        self._category.set_packages([])
        self.categoryChanged.emit()
        installed_ids = [v.model.id for v in self._installed.pkgs]

        def load():
            try:
                if key == catalog.CLI:
                    pkgs = catalog.cli_popular(self._working('brew', 'cargo'))
                else:
                    pkgs = catalog.flathub_category(self.core.http_client, key, installed_ids, self.i18n)
            except Exception:
                traceback.print_exc()
                pkgs = []

            self._category_loaded.emit(key, pkgs)

        Thread(target=load, daemon=True).start()

    def _on_category(self, key: str, pkgs: list):
        if key == self._category_key:  # not an older category
            self._show(self._category, [PackageView(p, self.i18n) for p in pkgs])
            self._category_loading = False
            self.categoryChanged.emit()

    @pyqtSlot(str, int)
    def requestInfo(self, model: str, row: int):
        model = self._model(model)
        view = model.view(row) if model else None

        if view:
            self._start(self.thread_info, 'pkg', view)

    @pyqtSlot(str, int)
    def requestScreenshots(self, model: str, row: int):
        model = self._model(model)
        view = model.view(row) if model else None

        if view:
            self._start(self.thread_screenshots, 'pkg', view)

    def _pkg_id(self, view: PackageView) -> str:
        return self._installed.value(view, 'pkgId') if view else ''

    def _on_screenshots(self, res: dict):
        self.screenshotsReady.emit(self._pkg_id(res.get('pkg')), [s for s in res.get('screenshots') or () if s])
        self._next(self.thread_screenshots)

    def _on_info(self, info: dict):
        view = info.get('__app__')
        gem = view.model.gem_name if view else ''
        rows = []

        for attr in sorted(info):
            value = info[attr]

            if attr in INFO_IGNORED or value is None or value == '':
                continue

            if not isinstance(value, str) and isinstance(value, Iterable):
                value = ', '.join(str(v).strip() for v in value if v)
            else:
                value = str(value).strip()

            value = self.i18n.get(f'{gem}.info.{attr.lower()}.{value.lower()}', value)
            label = self.i18n.get(f'{gem}.info.{attr.lower()}', self.i18n.get(attr.lower(), attr))
            rows.append({'label': label.capitalize(), 'value': value})

        self.infoReady.emit(self._pkg_id(view), rows)
        self._next(self.thread_info)

    @pyqtSlot(str, int)
    def launch(self, model: str, row: int):
        model = self._model(model)
        view = model.view(row) if model else None

        if view and not self.thread_launch.isRunning():
            self.thread_launch.pkg = view
            self.thread_launch.start()

    # ------------------------------------------------------------------ actions
    @pyqtProperty(QObject, constant=True)
    def actionWatcher(self):
        return self.watcher

    @pyqtProperty(str, notify=logChanged)
    def log(self) -> str:
        """ the output of the commands of the last action (the pseudo-terminal) """
        return self._log

    @pyqtProperty(str, constant=True)
    def homeFolder(self) -> str:
        return QUrl.fromLocalFile(os.path.expanduser('~')).toString()

    @pyqtSlot(result=str)
    def logFileName(self) -> str:
        return f"stratotanker-{datetime.now():%Y-%m-%d_%H-%M}.txt"

    @pyqtSlot(str)
    def saveLog(self, path: str):
        """ the output of the last action as a text file """
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(self._log)
        except OSError as e:
            self.message.emit('Esporta log', f'Impossibile salvare il file: {e.strerror or e}')

    def _append_log(self, text: str):
        self._log += plain(text) + '\n'
        self.logChanged.emit()

    def _bind(self, action, finished):
        self.watcher.bind(action)
        action.signal_finished.connect(finished)
        return action

    def _begin(self, action, text: str) -> bool:
        if self._busy:
            self.message.emit('Attendi', "C'è già un'azione in corso.")
            return False

        self.watcher.action = action
        self._log = ''
        self.logChanged.emit()
        self._set_busy(True, text)
        return True

    def _end(self, what: str, success: bool):
        self._set_busy(False)
        self.watcher.action = None
        self.actionFinished.emit(what, success)
        self.refresh()
        Thread(target=send, args=(TRAY, 'check'), daemon=True).start()  # the tray icon, if running, checks again

    def _root_password(self, action: SoftwareAction, pkg) -> tuple:
        """ (proceed, password): asked before the action when the gem needs it """
        if user.is_root() or not self.manager.requires_root(action, pkg):
            return True, None

        from bauh.view.qt.root import RootDialog
        valid, password = RootDialog.ask_password(self.core.context, i18n=self.i18n)
        return valid, password

    def _ask_password_for_action(self):
        from bauh.view.qt.root import RootDialog
        valid, password = RootDialog.ask_password(self.core.context, i18n=self.i18n)
        self.watcher.set_password(valid, password)

    @pyqtSlot('QVariantMap')
    def formChanged(self, values: dict):
        self.watcher.change(values)

    @pyqtSlot(bool, 'QVariantMap')
    def answer(self, confirmed: bool, values: dict):
        self.watcher.answer(confirmed, values)

    @pyqtSlot()
    def stopAction(self):
        if self.watcher.action:
            self.watcher.action.stop = True

    def _view(self, model: str, row: int) -> Optional[PackageView]:
        model = self._model(model)
        return model.view(row) if model else None

    @pyqtSlot(str, int)
    def install(self, model: str, row: int):
        view = self._view(model, row)

        if not view:
            return

        proceed, password = self._root_password(SoftwareAction.INSTALL, view.model)

        if proceed and self._begin(self.thread_install, f'Installazione di {view.model.name}…'):
            self.thread_install.pkg, self.thread_install.root_pwd = view, password
            self.thread_install.start()

    def _on_installed(self, res: dict):
        if not res.get('success') and res.get('pkg'):
            self.message.emit('Installazione non riuscita', f"{res['pkg'].model.name}: i dettagli sono nell'output.")

        self._refresh_lists()
        self._end('install', bool(res.get('success')))

    def installed_view(self, view: Optional[PackageView]) -> Optional[PackageView]:
        """ the package as installed: the rows of the Home, Categories and Search come from the catalogs, and they lack
        what only the installed one has (e.g. Flatpak: user or system installation) """
        if not view:
            return view

        same = [v for v in self._installed.pkgs
                if v.model.gem_name == view.model.gem_name and v.model.id == view.model.id]

        if not same or any(v is view for v in same):  # 'is': equal Flatpak models are not the same row
            return view

        exact = [v for v in same if getattr(v.model, 'installation', None) == getattr(view.model, 'installation', None)]
        return (exact or same)[0]

    @pyqtSlot(str, int)
    def uninstall(self, model: str, row: int):
        view = self.installed_view(self._view(model, row))

        if not view:
            return

        proceed, password = self._root_password(SoftwareAction.UNINSTALL, view.model)

        if proceed and self._begin(self.thread_uninstall, f'Disinstallazione di {view.model.name}…'):
            self.thread_uninstall.pkg, self.thread_uninstall.root_pwd = view, password
            self.thread_uninstall.start()

    def _on_uninstalled(self, res: dict):
        if res.get('success'):
            for removed in res.get('removed') or (res['pkg'].model,):
                removed.installed = False

            self._sync_uninstalled(res['pkg'].model)
        elif res.get('pkg'):
            self.message.emit('Disinstallazione non riuscita', f"{res['pkg'].model.name}: i dettagli sono nell'output.")

        self._refresh_lists()
        self._end('uninstall', bool(res.get('success')))

    def _refresh_lists(self):
        for model in (self._home, self._category, self._results):
            for idx in range(model.count):
                model.refresh_row(idx)

    def _sync_uninstalled(self, removed):
        """ the rows of the other lists of the package removed (they are other objects: see installed_view) """
        for model in (self._home, self._category, self._results):
            for idx, view in enumerate(model.pkgs):
                if view.model is not removed and view.model.gem_name == removed.gem_name \
                        and view.model.id == removed.id and view.model.installed:
                    view.model.installed = False
                    model.refresh_row(idx)

    def _sync_installed(self):
        """ after the installed packages are read again: the 'installed' state of the rows of the other lists """
        installed = {(v.model.gem_name, v.model.id) for v in self._installed.pkgs}

        for model in (self._home, self._category, self._results):
            for idx, view in enumerate(model.pkgs):
                state = (view.model.gem_name, view.model.id) in installed

                if bool(view.model.installed) != state:
                    view.model.installed = state
                    model.refresh_row(idx)

    @pyqtSlot()
    def upgradeSelected(self):
        if self._updates.count and self._begin(self.thread_upgrade, 'Aggiornamento dei pacchetti selezionati…'):
            self.thread_upgrade.pkgs = list(self._updates.pkgs)
            self.thread_upgrade.start()

    @pyqtSlot(str, int)
    def upgradeOne(self, model: str, row: int):
        view = self._view(model, row)

        if view and self._begin(self.thread_upgrade, f'Aggiornamento di {view.model.name}…'):
            view.update_checked = True
            self.thread_upgrade.pkgs = [view]
            self.thread_upgrade.start()

    @pyqtSlot()
    def openSettings(self):
        """ bauh's settings window (Qt widgets, for now): the one already open, if any """
        from bauh.view.kirigami.settings import StratoSettingsWindow

        try:
            if self._settings and self._settings.isVisible():
                self._settings.activateWindow()
                return self._settings
        except RuntimeError:
            pass  # closed and deleted

        self.manager.cache_available_managers()
        self._settings = StratoSettingsWindow(manager=self.manager, i18n=self.i18n, backend=self)
        self._settings.show()
        return self._settings

    def _on_upgraded(self, res: dict):
        self._end('upgrade', bool(res.get('success')))

    # the actions of the gems (custom actions): for the header buttons and the menu
    def _gen_actions(self) -> list:
        if self._custom_actions is None:
            self.manager.cache_available_managers()
            self._custom_actions = list(self.manager.gen_custom_actions())

        return self._custom_actions

    @pyqtProperty('QVariantList', constant=True)
    def actions(self) -> List[dict]:
        """ [{key, label, desc, icon, group}] — group: menu (in the ⋮ menu, in this order) | add (local file: the header
        button) | other (not shown: e.g. import / export, from the settings window) """
        menu = ['check_alignment', 'update_recipes', 'update_database', 'run_update']
        res = []

        for idx, action in enumerate(self._gen_actions()):
            method = action.manager_method
            group = 'menu' if method in menu else 'add' if method == 'install_local' else 'other'
            res.append({'key': str(idx), 'label': self.i18n.get(action.i18n_label_key, action.i18n_label_key),
                        'desc': self.i18n.get(action.i18n_description_key, '') if action.i18n_description_key else '',
                        'icon': icon_source(action.icon_path) if action.icon_path else '',
                        'group': group, 'method': method})

        res.sort(key=lambda a: menu.index(a['method']) if a['method'] in menu else len(menu))  # stable
        return res

    def run_method(self, method: str) -> bool:
        """ runs the action of a gem by its method (e.g. 'export_apps'); False if there is none """
        key = next((a['key'] for a in self.actions if a['method'] == method), None)

        if key is None:
            return False

        self.runAction(key)
        return True

    @pyqtSlot(str)
    def runAction(self, key: str):
        try:
            action = self._gen_actions()[int(key)]
        except (ValueError, IndexError):
            return

        self._run_custom(action)

    @pyqtSlot()
    def installLocal(self):
        """ the header button: a local file (AppImage, Flatpak, RPM), whatever its type """
        self.run_method('install_local')

    def install_github(self, repo: str, kind: str):
        """ the package of a GitHub repository added in the settings ('appimage' | 'flatpak') """
        portable = self.manager.get_portable_actions()

        if portable:
            self._run_custom(portable.github_action(repo, kind))

    def uninstall_package(self, kind: str, package: str) -> bool:
        """ an installed package by its gem and AppImage name / Flatpak app id (asks as the 'Uninstall' button) """
        for row, view in enumerate(self._installed.pkgs):
            model = view.model

            if model.gem_name == kind and package in (model.id, model.name):
                self.uninstall('installed', row)
                return True

        return False

    def _run_custom(self, action):
        password = None
        if action.requires_root and not user.is_root():
            from bauh.view.qt.root import RootDialog
            valid, password = RootDialog.ask_password(self.core.context, i18n=self.i18n)

            if not valid:
                return

        label = self.i18n.get(action.i18n_status_key, action.i18n_label_key)

        if self._begin(self.thread_custom, label):
            self.thread_custom.custom_action, self.thread_custom.pkg = action, None
            self.thread_custom.root_pwd = password
            self.thread_custom.start()

    def _on_custom_done(self, res: dict):
        if not res.get('success') and res.get('error'):
            self.message.emit('Avviso', self.i18n.get(res['error'], res['error']))

        self._end('custom', bool(res.get('success')))

    @pyqtSlot(int)
    def installBundle(self, index: int):
        if not 0 <= index < len(self._bundles):
            return

        bundle = self._bundles[index]
        items = []
        installed = {(v.model.gem_name, v.model.id) for v in self._installed.pkgs} | \
                    {(v.model.gem_name, v.model.name) for v in self._installed.pkgs}

        for item in bundle['items']:
            found = catalog.bundle_package(item, self._working(item['gem']), self.i18n)

            if found:
                man, pkg = found
                pkg.installed = (item['gem'], item['id']) in installed
                items.append((man, pkg))
            else:
                self._append_log(f"{item['name']}: tipo {item['gem']} non disponibile")

        if items and self._begin(self.thread_bundle, f"{bundle['name']}…"):
            self.thread_bundle.name, self.thread_bundle.items = bundle['name'], items
            self.thread_bundle.start()

    def _on_bundle_done(self, res: dict):
        self._end('bundle', bool(res.get('success')))
