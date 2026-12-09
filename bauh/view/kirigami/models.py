"""
The package lists shown by the Kirigami interface: QML list models over bauh's PackageView objects.
"""
import os
from typing import List, Optional, Callable

from PyQt6.QtCore import QAbstractListModel, QModelIndex, Qt, pyqtSignal, pyqtSlot, pyqtProperty, QUrl
from PyQt6.QtGui import QIcon

from bauh.commons.view_utils import get_human_size_str
from bauh.view.qt.view_model import PackageView
from bauh.view.util.translation import I18n

ROLES = ('pkgId', 'name', 'desc', 'version', 'newVersion', 'gem', 'gemLabel', 'gemIcon', 'typeLabel', 'origin', 'appIcon',
         'installed', 'runnable', 'canUninstall', 'canUpdate', 'selected', 'size')


def icon_source(path_or_name: Optional[str]) -> str:
    """ what QML's Kirigami.Icon takes: a file URL for a path, a URL as it is, otherwise an icon theme name """
    if not path_or_name:
        return ''

    if path_or_name.startswith('/'):
        return QUrl.fromLocalFile(path_or_name).toString() if os.path.exists(path_or_name) else ''

    return path_or_name


def gem_label(gem: str, i18n: I18n) -> str:
    return i18n.get(f'gem.{gem}.label', gem.capitalize())


class PackageModel(QAbstractListModel):
    countChanged = pyqtSignal()

    def __init__(self, i18n: I18n, parent=None):
        super(PackageModel, self).__init__(parent)
        self.i18n = i18n
        self.pkgs: List[PackageView] = []
        self._roles = {Qt.ItemDataRole.UserRole + 1 + idx: role for idx, role in enumerate(ROLES)}

    # ------------------------------------------------------------------ Qt model
    def roleNames(self):
        return {key: role.encode() for key, role in self._roles.items()}

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.pkgs)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.pkgs):
            return None

        name = self._roles.get(role)
        return self.value(self.pkgs[index.row()], name) if name else None

    def value(self, view: PackageView, role: str):
        pkg = view.model

        if role == 'pkgId':  # unique in a list, unlike the name
            return f'{pkg.gem_name}:{pkg.id}:{getattr(pkg, "installation", "")}:{getattr(pkg, "branch", "")}'
        if role == 'name':
            return pkg.name or ''
        if role == 'desc':
            return pkg.description or ''
        if role == 'version':
            return pkg.version or ''
        if role == 'newVersion':  # '' when unknown (e.g. Flatpak only knows that there is an update)
            return str(pkg.latest_version) if pkg.update and pkg.latest_version and pkg.latest_version != pkg.version else ''
        if role == 'gem':
            return pkg.gem_name
        if role == 'gemLabel':
            return gem_label(pkg.gem_name, self.i18n)
        if role == 'gemIcon':
            return icon_source(pkg.get_type_icon_path())
        if role == 'typeLabel':
            return view.get_type_label()
        if role == 'origin':
            try:
                return pkg.get_publisher() or ''
            except Exception:
                return ''
        if role == 'appIcon':
            return self.app_icon(pkg)
        if role == 'installed':
            return bool(pkg.installed)
        if role == 'runnable':
            return bool(pkg.installed and pkg.can_be_run())
        if role == 'canUninstall':
            return bool(pkg.installed and pkg.can_be_uninstalled())
        if role == 'canUpdate':
            return bool(pkg.installed and pkg.update and pkg.can_be_updated())
        if role == 'selected':
            return bool(view.update_checked)
        if role == 'size':
            return get_human_size_str(pkg.size) if pkg.size else ''

    @staticmethod
    def app_icon(pkg) -> str:
        """ the icon cached on disk (a file or a theme icon, as in the Qt widgets table), the package's own icon file,
        the theme icon named as the package, its icon URL (Kirigami.Icon downloads it), the default icon of its type """
        disk_icon = pkg.get_disk_icon_path() if pkg.installed and pkg.supports_disk_cache() else None

        if disk_icon:
            source = icon_source(disk_icon)

            if source:
                return source

        if pkg.icon_url and not pkg.icon_url.startswith('http'):
            source = icon_source(pkg.icon_url)

            if source:
                return source

        # the icon theme knows the installed applications by their id: Flatpak apps export their icons there,
        # and so do many RPM packages (e.g. 'kamoso'). No download needed.
        for name in dict.fromkeys(n for n in (pkg.id, pkg.name) if n and pkg.installed and '/' not in str(n)):
            if QIcon.hasThemeIcon(str(name)):
                return str(name)

        if pkg.icon_url:  # downloaded by Kirigami.Icon
            return pkg.icon_url

        return icon_source(pkg.get_default_icon_path())

    # ------------------------------------------------------------------ for Python
    def set_packages(self, pkgs: List[PackageView]):
        self.beginResetModel()
        self.pkgs = list(pkgs)
        self.endResetModel()
        self.countChanged.emit()

    def view(self, row: int) -> Optional[PackageView]:
        return self.pkgs[row] if 0 <= row < len(self.pkgs) else None

    def filter(self, accept: Callable[[PackageView], bool]) -> List[PackageView]:
        return [p for p in self.pkgs if accept(p)]

    # ------------------------------------------------------------------ for QML
    def refresh_row(self, row: int):
        """ a package whose data (icon, description...) was still loading from the cache """
        if 0 <= row < len(self.pkgs):
            self.pkgs[row].update_model(self.pkgs[row].model)
            idx = self.index(row)
            self.dataChanged.emit(idx, idx)

    @pyqtProperty(int, notify=countChanged)
    def count(self) -> int:
        return len(self.pkgs)

    @pyqtSlot(int, result='QVariantMap')
    def get(self, row: int) -> dict:
        """ all the roles of a row (like ListModel.get) """
        view = self.view(row)
        return {role: self.value(view, role) for role in ROLES} if view else {}

    @pyqtSlot(int, bool)
    def setSelected(self, row: int, selected: bool):
        view = self.view(row)

        if view:
            view.update_checked = selected
            idx = self.index(row)
            self.dataChanged.emit(idx, idx)
            self.countChanged.emit()  # the 'selected' count shown by the pages depends on it

    @pyqtProperty(int, notify=countChanged)
    def selectedCount(self) -> int:
        return sum(1 for p in self.pkgs if p.update_checked)
