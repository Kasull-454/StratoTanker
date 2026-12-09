""" Mockup Kirigami di bauh: python3 run.py  (oppure: run.py --shots CARTELLA [stato...] per salvare le schermate) """
import os
import sys

import traceback

from PyQt6.QtCore import QTimer, QUrl, QMetaObject, Q_ARG, QVariant, QObject, QEvent, Qt
from PyQt6 import QtQuick  # noqa: F401  (the window is then a QQuickWindow, with grabWindow)
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtWidgets import QApplication

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
GEMS = ('flatpak', 'brew', 'appimage', 'kde', 'scramjet', 'cargo', 'ostree')
STATES = ('updates', 'installed', 'details', 'details-new', 'explore', 'search', 'typing', 'busy')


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
        name = focus.metaObject().className() if focus else ''

        if any(t in name for t in self.TEXT_INPUTS):
            return False  # typing in a field: nothing to do

        QMetaObject.invokeMethod(window, 'typeToSearch', Q_ARG(QVariant, text))
        return True


def main():
    shots = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] == '--shots' else None
    os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'org.kde.desktop')  # the Plasma style (Kirigami's own)
    app = QApplication(sys.argv[:1])
    app.setDesktopFileName('bauh')

    engine = QQmlApplicationEngine()
    ctx = engine.rootContext()
    ctx.setContextProperty('gemIcons', {g: QUrl.fromLocalFile(f'{ROOT}/bauh/gems/{g}/resources/img/{g}.svg').toString()
                                        for g in GEMS})
    logo = '/usr/share/pixmaps/fedora-logo-sprite.svg'
    ctx.setContextProperty('distroLogo', QUrl.fromLocalFile(logo).toString() if os.path.exists(logo) else 'distributor-logo')
    engine.load(QUrl.fromLocalFile(f'{HERE}/Main.qml'))

    if not engine.rootObjects():
        sys.exit(1)

    window = engine.rootObjects()[0]
    type_to_search = TypeToSearch(window)
    window.installEventFilter(type_to_search)

    if shots:
        os.makedirs(shots, exist_ok=True)
        queue = list(sys.argv[3:] or STATES)

        def grab(state: str):
            try:
                window.grabWindow().save(f'{shots}/{state}.png')
            except Exception:
                traceback.print_exc()
            next_state()

        def next_state():
            if not queue:
                app.quit()
                return
            state = queue.pop(0)

            try:  # a QML function: called through the meta object
                QMetaObject.invokeMethod(window, 'shotState', Q_ARG(QVariant, state))
            except Exception:
                traceback.print_exc()

            QTimer.singleShot(1200, lambda: grab(state))

        QTimer.singleShot(1500, next_state)

    sys.exit(app.exec())


if __name__ == '__main__':
    main()
