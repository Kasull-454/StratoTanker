import os
from typing import Callable, Optional

from PyQt6.QtCore import QFileSystemWatcher, QTimer, QObject
from PyQt6.QtGui import QPalette, QColor

from bauh.view.util.kde_colors import ColorScheme, get_user_config_file, mix

Role, Group = QPalette.ColorRole, QPalette.ColorGroup


def build_palette(scheme: ColorScheme) -> QPalette:
    """ maps the KDE color scheme to a QPalette the same way KColorScheme does (without the disabled 'effects') """
    def color(group: str, role: str) -> QColor:
        return QColor(*scheme.get(group, role))

    button_bg = color('Button', 'BackgroundNormal')
    roles = {
        Role.Window: color('Window', 'BackgroundNormal'),
        Role.WindowText: color('Window', 'ForegroundNormal'),
        Role.Base: color('View', 'BackgroundNormal'),
        Role.AlternateBase: color('View', 'BackgroundAlternate'),
        Role.Text: color('View', 'ForegroundNormal'),
        Role.PlaceholderText: color('View', 'ForegroundInactive'),
        Role.Button: button_bg,
        Role.ButtonText: color('Button', 'ForegroundNormal'),
        Role.BrightText: color('Selection', 'ForegroundNormal'),
        Role.Highlight: color('Selection', 'BackgroundNormal'),
        Role.HighlightedText: color('Selection', 'ForegroundNormal'),
        Role.ToolTipBase: color('Tooltip', 'BackgroundNormal'),
        Role.ToolTipText: color('Tooltip', 'ForegroundNormal'),
        Role.Link: color('View', 'ForegroundLink'),
        Role.LinkVisited: color('View', 'ForegroundVisited'),
        Role.Light: button_bg.lighter(135),
        Role.Midlight: button_bg.lighter(115),
        Role.Mid: button_bg.darker(135),
        Role.Dark: button_bg.darker(170),
        Role.Shadow: button_bg.darker(300)
    }

    palette = QPalette()

    for role, value in roles.items():
        palette.setColor(Group.Active, role, value)
        palette.setColor(Group.Inactive, role, value)
        palette.setColor(Group.Disabled, role, value)

    # disabled text: halfway between the background and the 'inactive' foreground (like Breeze's default effect)
    for role, bg_group, fg_group in ((Role.WindowText, 'Window', 'Window'), (Role.Text, 'View', 'View'),
                                     (Role.ButtonText, 'Button', 'Button')):
        disabled = mix(scheme.get(bg_group, 'BackgroundNormal'), scheme.get(fg_group, 'ForegroundInactive'), 0.6)
        palette.setColor(Group.Disabled, role, QColor(*disabled))

    palette.setColor(Group.Disabled, Role.Highlight, QColor(*mix(scheme.get('Window', 'BackgroundNormal'),
                                                                 scheme.get('Selection', 'BackgroundNormal'), 0.4)))
    return palette


class ColorSchemeWatcher(QObject):
    """
    Calls 'callback' when the user changes the Plasma color scheme.
    'kdeglobals' is replaced (not edited) when saved, so the file is watched again after every change and its folder
    is watched too (to notice it when it does not exist yet).
    """

    def __init__(self, callback: Callable[[], None], parent: Optional[QObject] = None):
        super(ColorSchemeWatcher, self).__init__(parent)
        self.callback = callback
        self.file = get_user_config_file()
        self.watcher = QFileSystemWatcher(self)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(300)  # Plasma writes the file several times in a row
        self.timer.timeout.connect(self._changed)
        self.watcher.fileChanged.connect(self._schedule)
        self.watcher.directoryChanged.connect(self._schedule)
        self._last_mtime = self._read_mtime()
        self._watch()

    def _watch(self):
        folder = os.path.dirname(self.file)

        if os.path.isdir(folder) and folder not in self.watcher.directories():
            self.watcher.addPath(folder)

        if os.path.isfile(self.file) and self.file not in self.watcher.files():
            self.watcher.addPath(self.file)

    def _read_mtime(self) -> Optional[float]:
        try:
            return os.path.getmtime(self.file)
        except OSError:
            return None

    def _schedule(self, path: str):
        self.timer.start()

    def _changed(self):
        self._watch()
        mtime = self._read_mtime()

        if self._last_mtime != mtime:  # the folder changes for any file inside '~/.config'
            self._last_mtime = mtime
            self.callback()

    def stop(self):
        self.timer.stop()
        paths = self.watcher.files() + self.watcher.directories()

        if paths:
            self.watcher.removePaths(paths)
