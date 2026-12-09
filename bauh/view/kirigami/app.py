"""
StratoTanker: bauh with a Kirigami interface.  python -m bauh.view.kirigami
"""
import os
import sys
import traceback

from PyQt6 import QtQuick  # noqa: F401  (the root window is then a QQuickWindow)
from PyQt6.QtCore import QUrl, QObject, QEvent, Qt, QMetaObject, Q_ARG, QVariant, QTimer
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from bauh import app_args, __version__
from bauh.manage import new_core
from bauh.view.core.config import CoreConfigManager
from bauh.view.kirigami.backend import Backend
from bauh.view.kirigami.instance import Instance, WINDOW
from bauh.view.util import logs

APP_NAME = 'StratoTanker'
QML_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'qml')
ICON_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', 'stratotanker.svg')


class TypeToSearch(QObject):
    """ a letter typed while no text field has the focus starts a search with it (QML: typeToSearch) """

    TEXT_INPUTS = ('TextInput', 'TextEdit', 'TextField', 'TextArea', 'SearchField')

    def eventFilter(self, window, event) -> bool:
        if event.type() != QEvent.Type.KeyPress:
            return False

        text = event.text()
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.ShiftModifier & ~Qt.KeyboardModifier.KeypadModifier

        if len(text) != 1 or not text.isprintable() or text.isspace() or modifiers != Qt.KeyboardModifier.NoModifier:
            return False

        focus = window.activeFocusItem()

        if focus and any(t in focus.metaObject().className() for t in self.TEXT_INPUTS):
            return False  # typing in a field: nothing to do

        QMetaObject.invokeMethod(window, 'typeToSearch', Q_ARG(QVariant, text))
        return True


def _take_shots(app: QApplication, window, folder: str, states: list):
    """ STRATOTANKER_SHOTS=folder[:state,...]: saves screenshots of some states, then quits (for checks) """
    os.makedirs(folder, exist_ok=True)

    def next_state():
        if not states:
            app.quit()
            return

        state = states.pop(0)

        try:
            QMetaObject.invokeMethod(window, 'shotState', Q_ARG(QVariant, state))
        except Exception:
            traceback.print_exc()

        QTimer.singleShot(2500, lambda: (window.grabWindow().save(f'{folder}/{state}.png'), next_state()))

    QTimer.singleShot(int(os.getenv('STRATOTANKER_SHOTS_WAIT', '15000')), next_state)


def _run_command(window, backend: Backend, command: str, token: str):
    """ a command of the tray icon, or of StratoTanker opened again: 'show' | 'updates' | 'settings' """
    if command == 'updates':
        QMetaObject.invokeMethod(window, 'go', Q_ARG(QVariant, 'updates'))

    settings = backend.openSettings() if command == 'settings' else None
    target = settings.windowHandle() if settings else window

    if not settings:
        window.setVisible(True)

    if token:
        os.environ['XDG_ACTIVATION_TOKEN'] = token  # Qt uses it to bring the window to the front (Wayland)

    target.requestActivate()
    os.environ.pop('XDG_ACTIVATION_TOKEN', None)  # not for the processes started from here


def main():
    args = app_args.read()

    if args.tray:
        from bauh.view.kirigami.tray import main as tray_main
        return tray_main()

    logger = logs.new_logger(APP_NAME, bool(args.logs))
    command = 'settings' if args.settings else 'updates' if args.updates else 'show'
    instance = Instance(WINDOW)

    # a single window (not for the checks and --reset, which do not open one to use)
    if not os.getenv('STRATOTANKER_SHOTS') and not args.reset \
            and not instance.claim_or_send(command, os.getenv('XDG_ACTIVATION_TOKEN')):
        logger.info("StratoTanker is already running: its window is shown")
        return

    app_config = CoreConfigManager().get_config()

    os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'org.kde.desktop')  # the Plasma style (Kirigami's own)
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setDesktopFileName(os.getenv('BAUH_DESKTOP_ENTRY') or 'stratotanker')
    app.setWindowIcon(QIcon.fromTheme('stratotanker', QIcon(ICON_FILE)))

    if not QIcon.themeName() or QIcon.themeName() == 'hicolor':  # outside Plasma (no platform theme)
        QIcon.setThemeName('breeze-dark' if app.palette().window().color().lightness() < 128 else 'breeze')

    core = new_core(args, app_config, logger)
    backend = Backend(core, logger)

    engine = QQmlApplicationEngine()
    engine.warnings.connect(lambda warnings: [print(w.toString(), file=sys.stderr) for w in warnings])  # QML errors
    engine.rootContext().setContextProperty('backend', backend)
    engine.load(QUrl.fromLocalFile(os.path.join(QML_DIR, 'Main.qml')))

    if not engine.rootObjects():
        sys.exit(1)

    window = engine.rootObjects()[0]
    type_to_search = TypeToSearch(window)
    window.installEventFilter(type_to_search)
    instance.received.connect(lambda cmd, token: _run_command(window, backend, cmd, token))
    app.aboutToQuit.connect(instance.close)
    backend.start()

    if command != 'show':
        QTimer.singleShot(0, lambda: _run_command(window, backend, command, ''))

    shots = os.getenv('STRATOTANKER_SHOTS')
    if shots:
        folder, _, states = shots.partition(':')
        _take_shots(app, window, folder, [s for s in states.split(',') if s] or ['updates', 'installed'])

    sys.exit(app.exec())
