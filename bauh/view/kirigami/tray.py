"""
StratoTanker's tray icon: a process of its own (python -m bauh.view.kirigami.tray, or 'stratotanker-tray'), so it stays
when the window is closed. It looks for updates every now and then (bauh's CLI, in another process), and opens
StratoTanker or brings its window to the front.
"""
import json
import logging
import os
import signal
import subprocess
import sys
from collections import Counter
from threading import Thread
from typing import Callable, Dict, List, Optional

from PyQt6.QtCore import QObject, QMetaType, QRectF, Qt, QTimer, pyqtSignal, pyqtSlot, qEnvironmentVariable
from PyQt6.QtDBus import QDBus, QDBusArgument, QDBusConnection, QDBusMessage
from PyQt6.QtGui import QColor, QIcon, QPainter, QPalette
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from bauh import ROOT_DIR, __version__
from bauh.api.paths import AUTOSTART_DIR
from bauh.commons.internet import InternetChecker
from bauh.view.core.config import CoreConfigManager
from bauh.view.kirigami.instance import Instance, TRAY, WINDOW, send
from bauh.view.util import logs

APP_NAME = 'StratoTanker'
ICON_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', 'stratotanker.svg')
SOURCE_DIR = os.path.dirname(ROOT_DIR)  # where 'python -m bauh...' finds bauh, installed or not
AUTOSTART_FILE = f'{AUTOSTART_DIR}/stratotanker-tray.desktop'
FIRST_CHECK = 15  # seconds: not in the middle of the start of the session
RETRY = 60  # seconds: offline or failed check
TIMEOUT = 300  # seconds: a check that never ends (e.g. a remote that does not answer)
TYPES = {'flatpak': 'Flatpak', 'appimage': 'AppImage', 'brew': 'Homebrew', 'cargo': 'Cargo', 'kde': 'KDE Store',
         'scramjet': 'ScramJet', 'ostree': 'rpm-ostree', 'ujust': 'ujust update'}


# ------------------------------------------------------------------ start (also used by the settings window)
def _quoted(arg: str) -> str:
    """ an argument of the 'Exec' key of a desktop entry """
    for char in ('\\', '"', '`', '$'):
        arg = arg.replace(char, f'\\{char}')

    return '"' + arg.replace('\\', '\\\\').replace('%', '%%') + '"'


def desktop_entry() -> str:
    return '\n'.join(('[Desktop Entry]', 'Type=Application', 'Name=StratoTanker (tray)',
                      "Comment=Controlla gli aggiornamenti e li segnala nell'area di notifica",
                      f'Exec={_quoted(sys.executable)} -m bauh.view.kirigami.tray',
                      f'Path={SOURCE_DIR}', 'Icon=stratotanker', 'Terminal=false', 'NoDisplay=true', ''))


def is_autostart() -> bool:
    return os.path.isfile(AUTOSTART_FILE)


def set_autostart(enabled: bool):
    """ starts (or not) with the session """
    if enabled:
        os.makedirs(AUTOSTART_DIR, exist_ok=True)

        with open(AUTOSTART_FILE, 'w', encoding='utf-8') as f:
            f.write(desktop_entry())
    elif os.path.lexists(AUTOSTART_FILE):
        os.remove(AUTOSTART_FILE)


def start_module(module: str, *args: str, env: Optional[dict] = None) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, '-m', module, *args], cwd=SOURCE_DIR, env=env, start_new_session=True,
                            stdin=subprocess.DEVNULL)


# ------------------------------------------------------------------ updates
def parse_updates(output: str) -> Optional[List[dict]]:
    """ the updates printed by 'bauh-cli updates -f json' (None: not a valid list) """
    for line in reversed(output.strip().splitlines()):  # a gem may print something before
        try:
            data = json.loads(line)
        except ValueError:
            continue

        if isinstance(data, list) and all(isinstance(u, dict) for u in data):
            return data


def stop_check(process: Optional[subprocess.Popen]):
    """ the check and the commands it started (flatpak, git...): its whole process group, which is only its own """
    if process and process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except OSError:
            pass  # it has just ended


def list_updates(logger: logging.Logger, started: Callable[[subprocess.Popen], None] = lambda p: None) \
        -> Optional[List[dict]]:
    """ None: unknown (offline, or the check failed)
    :param started: called with the process of the check """
    if not InternetChecker(offline=False).is_available():
        logger.info("Offline: the updates are not checked")
        return None

    try:
        process = subprocess.Popen([sys.executable, '-m', 'bauh.cli.app', 'updates', '-f', 'json'], cwd=SOURCE_DIR,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, errors='replace', start_new_session=True)
    except OSError as e:
        logger.warning(f"The updates could not be checked: {e}")
        return None

    started(process)

    try:
        output, errors = process.communicate(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        logger.warning(f"The check of the updates did not end in {TIMEOUT} seconds: stopped")
        stop_check(process)
        process.communicate()
        return None

    updates = parse_updates(output) if process.returncode == 0 else None

    if updates is None:
        logger.warning(f"The updates could not be checked (exit code {process.returncode}): {errors[-500:]}")

    return updates


def update_keys(updates: List[dict]) -> set:
    return {f"{u.get('type')}:{u.get('id')}:{u.get('version')}" for u in updates}


def describe(updates: List[dict]) -> Dict[str, str]:
    """ {title, body}: how many updates, and how many of each type """
    if not updates:
        return {'title': 'Tutto aggiornato', 'body': 'Non ci sono aggiornamenti disponibili.'}

    count = len(updates)
    types = Counter(str(u.get('type') or '?') for u in updates)
    labels = sorted(((TYPES.get(t.lower(), t), n) for t, n in types.items()), key=lambda i: i[0].lower())
    return {'title': '1 aggiornamento disponibile' if count == 1 else f'{count} aggiornamenti disponibili',
            'body': ' · '.join(f'{label}: {n}' for label, n in labels)}


def with_badge(icon: QIcon, color: QColor) -> QIcon:
    """ the icon with a dot at the bottom right (updates available) """
    res = QIcon()

    for size in (16, 22, 24, 32, 48, 64, 128):
        pixmap = icon.pixmap(size, size)

        if pixmap.isNull():
            continue

        ratio = pixmap.devicePixelRatio()
        width, height = pixmap.width() / ratio, pixmap.height() / ratio
        dot = min(width, height) * 0.42
        gap = max(1.0, dot * 0.14)
        area = QRectF(width - dot, height - dot, dot, dot)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)  # a gap around the dot
        painter.setBrush(Qt.GlobalColor.black)
        painter.drawEllipse(area.adjusted(-gap, -gap, gap, gap))
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        painter.setBrush(color)
        painter.drawEllipse(area)
        painter.end()
        res.addPixmap(pixmap)

    return res


class Notifier(QObject):
    """ the desktop notifications: a click on one (or on its button) opens the updates """
    opened = pyqtSignal(str)  # activation token

    SERVICE, PATH = 'org.freedesktop.Notifications', '/org/freedesktop/Notifications'

    def __init__(self, parent: Optional[QObject] = None):
        super(Notifier, self).__init__(parent)
        self.bus = QDBusConnection.sessionBus()
        self._id, self._token = 0, ''
        self.bus.connect(self.SERVICE, self.PATH, self.SERVICE, 'ActivationToken', self._on_token)
        self.bus.connect(self.SERVICE, self.PATH, self.SERVICE, 'ActionInvoked', self._on_action)

    def notify(self, title: str, body: str, actions: List[str]) -> bool:
        """ it takes the place of the previous one
        :param actions: [key, label, ...] """
        replaced = QDBusArgument()
        replaced.add(self._id, QMetaType.Type.UInt.value)
        action_list = QDBusArgument()
        action_list.add(actions, QMetaType.Type.QStringList.value)

        message = QDBusMessage.createMethodCall(self.SERVICE, self.PATH, self.SERVICE, 'Notify')
        message.setArguments([APP_NAME, replaced, 'stratotanker', title, body, action_list,
                              {'desktop-entry': 'stratotanker'}, -1])
        reply = self.bus.call(message, QDBus.CallMode.Block, 3000)

        if reply.type() != QDBusMessage.MessageType.ReplyMessage or not reply.arguments():
            logging.getLogger(APP_NAME).warning(f"Notification not shown: {reply.errorMessage()}")
            return False

        self._id, self._token = int(reply.arguments()[0]), ''
        return True

    @pyqtSlot(QDBusMessage)
    def _on_token(self, message: QDBusMessage):
        args = message.arguments()

        if len(args) == 2 and self._id and args[0] == self._id:
            self._token = str(args[1])  # it comes before ActionInvoked

    @pyqtSlot(QDBusMessage)
    def _on_action(self, message: QDBusMessage):
        args = message.arguments()

        if len(args) == 2 and self._id and args[0] == self._id:
            token, self._token = self._token, ''
            self.opened.emit(token)


class TrayIcon(QSystemTrayIcon):
    _checked = pyqtSignal(object)  # [updates] or None (unknown)

    def __init__(self, logger: logging.Logger):
        super(TrayIcon, self).__init__()
        self.logger = logger
        self.updates: List[dict] = []
        self.notified = set()  # the updates already notified
        self.checking, self.check_again, self.asked = False, False, False
        self.interval, self.notifications = 5, True
        self.process: Optional[subprocess.Popen] = None  # StratoTanker, if started from here
        self.check_process: Optional[subprocess.Popen] = None

        self.notifier = Notifier(self)
        self.notifier.opened.connect(lambda token: self.open('updates', token))

        self.menu = QMenu()
        self.menu.addAction(QIcon.fromTheme('stratotanker', QIcon(ICON_FILE)), 'Apri StratoTanker') \
            .triggered.connect(lambda: self.open('show'))
        self.action_check = self.menu.addAction(QIcon.fromTheme('view-refresh'), '')
        self.action_check.triggered.connect(lambda: self.check(asked=True))
        self.menu.addAction(QIcon.fromTheme('configure'), 'Impostazioni') \
            .triggered.connect(lambda: self.open('settings'))
        self.menu.addSeparator()
        self.menu.addAction(QIcon.fromTheme('application-exit'), 'Esci').triggered.connect(QApplication.quit)
        self.setContextMenu(self.menu)
        self.activated.connect(self._on_activated)

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.check)
        self._checked.connect(self._on_checked)
        self.load_config()
        self._set_checking(False)

    # ------------------------------------------------------------------ look
    def load_config(self):
        """ the 'Tray' tab of the settings (and the notifications), at the start and when they are saved """
        config = CoreConfigManager().get_config()
        tray = config['ui']['tray']
        self.notifications = bool(config['system']['notifications'])

        try:
            self.interval = max(1, int(config['updates']['check_interval']))
        except (TypeError, ValueError):
            self.interval = 5

        self.icon_default = QIcon(tray['default_icon'] or '')

        if self.icon_default.pixmap(22, 22).isNull():  # not set, or no longer there
            self.icon_default = QIcon.fromTheme('stratotanker', QIcon(ICON_FILE))

        self.icon_updates = QIcon(tray['updates_icon'] or '')

        if self.icon_updates.pixmap(22, 22).isNull():
            self.icon_updates = with_badge(self.icon_default,
                                           QApplication.palette().color(QPalette.ColorRole.Highlight))

        if self.timer.isActive():  # the new interval
            self.timer.start(min(self.timer.remainingTime(), self.interval * 60 * 1000))

        self._refresh()

    def _refresh(self):
        self.setIcon(self.icon_updates if self.updates else self.icon_default)
        text = describe(self.updates)
        self.setToolTip(f"{APP_NAME}: {text['title'].lower()}" + (f"\n{text['body']}" if self.updates else ''))

    def _set_checking(self, checking: bool):
        self.checking = checking
        self.action_check.setEnabled(not checking)
        self.action_check.setText('Controllo in corso…' if checking else 'Controlla aggiornamenti')

    # ------------------------------------------------------------------ updates
    def check(self, asked: bool = False):
        """ :param asked: from the menu: the result is notified in any case """
        self.asked = self.asked or asked

        if self.checking:
            self.check_again = True  # something changed meanwhile
            return

        self.timer.stop()
        self._set_checking(True)

        def work():
            try:
                updates = list_updates(self.logger, lambda p: setattr(self, 'check_process', p))
            except Exception:
                self.logger.exception("The updates could not be checked")
                updates = None

            try:
                self._checked.emit(updates)
            except RuntimeError:
                pass  # closed meanwhile

        Thread(target=work, daemon=True).start()

    def _on_checked(self, updates: Optional[List[dict]]):
        self._set_checking(False)

        if self.check_again:  # this result may be old
            self.check_again = False
            self.check()
            return

        asked, self.asked = self.asked, False

        if updates is None:  # unknown: what is shown stays
            if asked:
                self.notifier.notify('Controllo non riuscito', 'Impossibile cercare gli aggiornamenti. Controlla la '
                                                               'connessione e riprova.', [])

            self.timer.start(min(RETRY, self.interval * 60) * 1000)
            return

        self.logger.info(f"{len(updates)} updates available")
        self.updates = updates
        keys = update_keys(updates)
        new = keys - self.notified
        self.notified = keys
        self._refresh()

        if asked or (new and self.notifications):
            text = describe(updates)
            actions = ['default', 'Mostra aggiornamenti', 'updates', 'Mostra aggiornamenti'] if updates else []
            self.notifier.notify(text['title'], text['body'], actions)

        self.timer.start(self.interval * 60 * 1000)

    def stop(self):
        """ closing: the check in progress ends too (not StratoTanker) """
        stop_check(self.check_process)

    # ------------------------------------------------------------------ StratoTanker
    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.open('show')

    def open(self, command: str, token: str = ''):
        """ StratoTanker's window, started or brought to the front: 'show' | 'updates' | 'settings' """
        token = token or qEnvironmentVariable('XDG_ACTIVATION_TOKEN')  # set by Qt when the icon is clicked
        os.unsetenv('XDG_ACTIVATION_TOKEN')  # it is used once

        if send(WINDOW, command, token):
            return

        if self.process:
            self.process.poll()  # if it has ended, it does not stay as a zombie; a second window is avoided by its lock

        env = {k: v for k, v in os.environ.items() if k != 'XDG_ACTIVATION_TOKEN'}

        if token:
            env['XDG_ACTIVATION_TOKEN'] = token

        args = () if command == 'show' else (f'--{command}',)
        self.process = start_module('bauh.view.kirigami', *args, env=env)

    def on_command(self, command: str, _: str):
        """ from StratoTanker: 'check' (an action ended), 'reload' (the settings were saved) """
        if command == 'reload':
            self.load_config()
        elif command == 'check':
            self.check()


def main():
    logger = logs.new_logger(f'{APP_NAME}-tray', '--logs' in sys.argv)
    instance = Instance(TRAY)

    if not instance.claim_or_send('show'):
        logger.info("The tray icon is already there")
        return

    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setDesktopFileName('stratotanker')
    app.setWindowIcon(QIcon.fromTheme('stratotanker', QIcon(ICON_FILE)))
    app.setQuitOnLastWindowClosed(False)

    tray = TrayIcon(logger)
    instance.received.connect(tray.on_command)
    app.aboutToQuit.connect(instance.close)
    app.aboutToQuit.connect(tray.stop)
    tray.show()
    tray.timer.start(FIRST_CHECK * 1000)
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
