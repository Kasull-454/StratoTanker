import operator
import os
from functools import reduce
from logging import Logger
from threading import Lock
from typing import List, Optional, Dict

from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QPixmap, QIcon, QCursor
from PyQt6.QtWidgets import QTableWidget, QTableView, QMenu, QToolButton, QWidget, \
    QHeaderView, QLabel, QHBoxLayout, QToolBar, QSizePolicy, QFrame, QVBoxLayout, QAbstractItemView

from bauh.api.abstract.cache import MemoryCache
from bauh.api.abstract.model import PackageStatus, CustomSoftwareAction
from bauh.api.abstract.view import MessageType
from bauh.commons.html import strip_html, bold
from bauh.commons.regex import RE_URL
from bauh.view.qt.components import IconButton, QCustomMenuAction, QCustomToolbar
from bauh.view.qt.dialog import ConfirmationDialog
from bauh.view.qt.native_look import NativeButtons
from bauh.view.qt.qt_utils import get_current_screen_geometry
from bauh.view.qt.thread import URLFileDownloader
from bauh.view.qt.view_model import PackageView
from bauh.view.util import resource
from bauh.view.util.translation import I18n


class UpgradeToggleButton(QToolButton):

    def __init__(self, pkg: Optional[PackageView], root: QWidget, i18n: I18n, checked: bool = True,
                 clickable: bool = True):
        super(UpgradeToggleButton, self).__init__()
        self.app_view = pkg
        self.root = root

        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setCheckable(True)

        if clickable:
            self.clicked.connect(self.change_state)

        if not clickable and not checked:
            self.setProperty('enabled', 'false')

        if not checked:
            self.click()

        if clickable:
            self.setToolTip('{} {}'.format(i18n['manage_window.apps_table.upgrade_toggle.tooltip'],
                                           i18n['manage_window.apps_table.upgrade_toggle.enabled.tooltip']))
        else:
            if not checked:
                self.setEnabled(False)

                tooltip = i18n['{}.update.disabled.tooltip'.format(pkg.model.gem_name)]

                if tooltip:
                    self.setToolTip(tooltip)
                else:
                    self.setToolTip('{} {}'.format(i18n['manage_window.apps_table.upgrade_toggle.tooltip'],
                                                   i18n['manage_window.apps_table.upgrade_toggle.disabled.tooltip']))
            else:
                self.setCheckable(False)

    def change_state(self, not_checked: bool):
        self.app_view.update_checked = not not_checked
        self.setProperty('toggled', str(self.app_view.update_checked).lower())
        self.root.update_bt_upgrade()
        self.style().unpolish(self)
        self.style().polish(self)


_native_buttons: Optional[NativeButtons] = None


def native_buttons() -> NativeButtons:
    global _native_buttons
    if _native_buttons is None:
        _native_buttons = NativeButtons()

    return _native_buttons


class PackageCard(QWidget):
    """
    A table row drawn as a rounded card: the widgets the table creates for each column go into fixed slots
    (icon | name + version over the description | publisher, type, actions and the install/update buttons)
    """
    SLOT_ICON, SLOT_NAME, SLOT_VERSION, SLOT_DESCRIPTION, SLOT_PUBLISHER, SLOT_TYPE, SLOT_INSTALL, SLOT_ACTIONS, \
        SLOT_UPDATE = range(9)
    RIGHT_ORDER = (SLOT_PUBLISHER, SLOT_TYPE, SLOT_ACTIONS, SLOT_INSTALL, SLOT_UPDATE)
    SLOT_WIDTHS = {SLOT_PUBLISHER: 130, SLOT_TYPE: 26, SLOT_ACTIONS: 140, SLOT_INSTALL: 110, SLOT_UPDATE: 44}

    def __init__(self):
        super(PackageCard, self).__init__()
        self.setLayout(QVBoxLayout())
        self.layout().setContentsMargins(5, 3, 5, 3)  # the gap between cards: the same on both sides (a non overlay scrollbar takes its own room)

        self.frame = QFrame()
        self.frame.setObjectName('pkg_card')
        self.frame.setLayout(QHBoxLayout())
        self.frame.layout().setContentsMargins(10, 6, 10, 6)
        self.frame.layout().setSpacing(10)
        self.layout().addWidget(self.frame)

        self.icon_box = QHBoxLayout()
        self.frame.layout().addLayout(self.icon_box)

        texts = QVBoxLayout()
        texts.setSpacing(0)
        self.title_box = QHBoxLayout()
        self.title_box.setSpacing(8)
        texts.addLayout(self.title_box)
        self.description_box = QHBoxLayout()
        texts.addLayout(self.description_box)
        self.frame.layout().addLayout(texts, 1)

        self.right_box = QHBoxLayout()
        self.right_box.setSpacing(4)
        self.right_box.addStretch(1)  # pushes the slots to the right edge: same position in every card
        self.frame.layout().addLayout(self.right_box)

        self.slots: Dict[int, QWidget] = {}
        # every card has the update button space (empty when there is nothing to update): otherwise a row redrawn
        # with it (e.g. right after an installation) would have its right side shifted compared to the others
        self.set_slot(self.SLOT_UPDATE, QLabel())

    def set_slot(self, slot: int, widget: QWidget):
        old = self.slots.get(slot)

        if old is widget:
            return

        if slot == self.SLOT_ICON:
            layout = self.icon_box
        elif slot in (self.SLOT_NAME, self.SLOT_VERSION):
            layout = self.title_box
        elif slot == self.SLOT_DESCRIPTION:
            layout = self.description_box
        else:
            layout = self.right_box

        if old is not None:
            idx = layout.indexOf(old)
            layout.removeWidget(old)
            old.deleteLater()
        else:
            idx = self._insert_index(slot, layout)

        self.slots[slot] = widget
        layout.insertWidget(idx, widget)

        if slot in (self.SLOT_NAME, self.SLOT_DESCRIPTION):
            widget.setMinimumWidth(1)  # a label never shrinks below its text otherwise: long texts would push the right side out

        if layout is self.right_box:  # the actions and the install/update buttons follow the system Qt style
            native_buttons().apply(widget)

        width = self.SLOT_WIDTHS.get(slot)
        if width:  # the same width in every card keeps the right side aligned like columns
            widget.setFixedWidth(width)

        if slot == self.SLOT_NAME and self.title_box.count() == 1:
            self.title_box.addStretch(1)

    def _insert_index(self, slot: int, layout) -> int:
        """ keeps the slots of a box in their order whatever order the table fills them in """
        if layout is self.right_box:
            order = self.RIGHT_ORDER
        elif layout is self.title_box:
            order = (self.SLOT_NAME, self.SLOT_VERSION)
        else:
            return layout.count()

        before = [s for s in order[:order.index(slot)] if s in self.slots]
        first = 0 if layout is self.right_box else -1  # the right box starts with a stretch
        return max((layout.indexOf(self.slots[s]) for s in before), default=first) + 1


class PackagesTable(QTableWidget):
    COL_NUMBER = 9
    DEFAULT_ICON_SIZE = QSize(16, 16)
    CARD_ICON_SIZE = QSize(32, 32)
    CARD_HEIGHT = 62

    def __init__(self, parent: QWidget, icon_cache: MemoryCache, download_icons: bool, logger: Logger):
        super(PackagesTable, self).__init__()
        self.setObjectName('table_packages')
        self.setParent(parent)
        self.window = parent
        self.download_icons = download_icons
        self.logger = logger
        self.setColumnCount(self.COL_NUMBER)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setShowGrid(False)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setVisible(False)
        self.horizontalHeader().setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Preferred)
        self.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalHeader().setDefaultSectionSize(self.CARD_HEIGHT)
        self._cards: Dict[int, PackageCard] = {}
        self.setHorizontalHeaderLabels(('' for _ in range(self.columnCount())))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Preferred)
        self.horizontalScrollBar().setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.verticalScrollBar().setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        self.file_downloader: Optional[URLFileDownloader] = None

        self.icon_cache = icon_cache
        self.lock_async_data = Lock()
        self.setRowHeight(80, 80)
        self.cache_type_icon = {}
        self.cache_default_icon: Dict[str, QIcon] = dict()
        self.i18n = self.window.i18n

    # every row is a single card (see PackageCard): the 'columns' are slots inside it
    def setColumnCount(self, columns: int):
        super(PackagesTable, self).setColumnCount(1)
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)

    def setRowCount(self, rows: int):
        super(PackagesTable, self).setRowCount(rows)
        self._cards = {r: c for r, c in self._cards.items() if r < rows}

    def removeRow(self, row: int):
        super(PackagesTable, self).removeRow(row)
        self._cards = {(r - 1 if r > row else r): c for r, c in self._cards.items() if r != row}

    def setCellWidget(self, row: int, col: int, widget: QWidget):
        card = self._cards.get(row)

        if card is None or self.indexWidget(self.model().index(row, 0)) is not card:
            card = PackageCard()
            self._cards[row] = card
            super(PackagesTable, self).setCellWidget(row, 0, card)

        card.set_slot(col, widget)

    def cellWidget(self, row: int, col: int) -> Optional[QWidget]:
        card = self._cards.get(row)
        return card.slots.get(col) if card else None

    def has_any_settings(self, pkg: PackageView):
        return pkg.model.has_history() or \
            pkg.model.can_be_downgraded() or \
            pkg.model.supports_ignored_updates() or \
            bool(pkg.model.get_custom_actions())

    def show_pkg_actions(self, pkg: PackageView):
        menu_row = QMenu()
        menu_row.setSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Preferred)
        menu_row.setObjectName('app_actions')
        menu_row.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

        if pkg.model.installed:

            if pkg.model.has_history():
                def show_history():
                    self.window.begin_show_history(pkg)

                menu_row.addAction(QCustomMenuAction(parent=menu_row,
                                                     label=self.i18n["manage_window.apps_table.row.actions.history"],
                                                     action=show_history,
                                                     button_name='app_history'))

            if pkg.model.can_be_downgraded():

                def downgrade():
                    if ConfirmationDialog(
                            title=self.i18n['manage_window.apps_table.row.actions.downgrade'],
                            body=self._parag(self.i18n['manage_window.apps_table.row.actions.downgrade.popup.body'].format(self._bold(str(pkg)))),
                            i18n=self.i18n).ask():
                        self.window.begin_downgrade(pkg)

                menu_row.addAction(QCustomMenuAction(parent=menu_row,
                                                     label=self.i18n["manage_window.apps_table.row.actions.downgrade"],
                                                     action=downgrade,
                                                     button_name='app_downgrade'))

            if pkg.model.supports_ignored_updates():
                if pkg.model.is_update_ignored():
                    action_label = self.i18n["manage_window.apps_table.row.actions.ignore_updates_reverse"]
                    button_name = 'revert_ignore_updates'
                else:
                    action_label = self.i18n["manage_window.apps_table.row.actions.ignore_updates"]
                    button_name = 'ignore_updates'

                def ignore_updates():
                    self.window.begin_ignore_updates(pkg)

                menu_row.addAction(QCustomMenuAction(parent=menu_row,
                                                     label=action_label,
                                                     button_name=button_name,
                                                     action=ignore_updates))

        custom_actions = pkg.model.get_custom_actions()
        if custom_actions:
            menu_row.addActions((self._map_custom_action(pkg, a, menu_row) for a in custom_actions))

        menu_row.adjustSize()
        menu_row.popup(QCursor.pos())
        menu_row.exec()

    def _map_custom_action(self, pkg: PackageView, action: CustomSoftwareAction, parent: QWidget) -> QCustomMenuAction:
        def custom_action():
            if action.i18n_confirm_key:
                body = self.i18n[action.i18n_confirm_key].format(bold(pkg.model.name))
            else:
                body = '{} ?'.format(self.i18n[action.i18n_label_key])

            if not action.requires_confirmation or ConfirmationDialog(icon=QIcon(pkg.model.get_type_icon_path()),
                                                                      title=self.i18n[action.i18n_label_key],
                                                                      body=self._parag(body),
                                                                      i18n=self.i18n).ask():
                self.window.begin_execute_custom_action(pkg, action)

        tip = self.i18n[action.i18n_description_key] if action.i18n_description_key else None
        return QCustomMenuAction(parent=parent,
                                 label=self.i18n[action.i18n_label_key],
                                 icon=QIcon(action.icon_path) if action.icon_path else None,
                                 tooltip=tip,
                                 action=custom_action)

    def refresh(self, pkg: PackageView):
        screen_width = get_current_screen_geometry(self.parent()).width()
        self._update_row(pkg, screen_width, update_check_enabled=False, change_update_col=False)

    def update_package(self, pkg: PackageView, screen_width: int, change_update_col: bool = False):
        if self.download_icons and pkg.model.icon_url and pkg.model.icon_url.startswith("http"):
            self._setup_file_downloader(max_workers=1, max_downloads=1)
            self.file_downloader.get(pkg.model.icon_url, pkg.table_index)

        self._update_row(pkg, screen_width, change_update_col=change_update_col)

    def _uninstall(self, pkg: PackageView):
        if ConfirmationDialog(title=self.i18n['manage_window.apps_table.row.actions.uninstall.popup.title'],
                              body=self._parag(
                                  self.i18n['manage_window.apps_table.row.actions.uninstall.popup.body'].format(
                                      self._bold(str(pkg)))),
                              i18n=self.i18n).ask():
            self.window.begin_uninstall(pkg)

    def _bold(self, text: str) -> str:
        return '<span style="font-weight: bold">{}</span>'.format(text)

    def _parag(self, text: str) -> str:
        return '<p>{}</p>'.format(text)

    def _install_app(self, pkgv: PackageView):

        body = self.i18n['manage_window.apps_table.row.actions.install.popup.body'].format(self._bold(str(pkgv)))

        confirm_icon = MessageType.INFO
        if not pkgv.model.is_trustable():
            warning = self.i18n["action.install.unverified.warning"]
            confirm_icon = MessageType.WARNING
            body += '<br/><br/> {}'.format(
                '<br/>'.join(('{}.'.format(phrase) for phrase in warning.split('.') if phrase)))

        if ConfirmationDialog(title=self.i18n['manage_window.apps_table.row.actions.install.popup.title'],
                              body=self._parag(body),
                              i18n=self.i18n,
                              confirmation_icon_type=confirm_icon).ask():
            self.window.install(pkgv)

    def _update_pkg_icon(self, url_: str,  content: Optional[bytes], table_idx: int):
        if not content:
            return content

        icon_data = self.icon_cache.get(url_)
        icon_was_cached = True

        if not icon_data:
            icon_bytes = content

            if not icon_bytes:
                return

            icon_was_cached = False
            pixmap = QPixmap()
            pixmap.loadFromData(icon_bytes)

            if not pixmap.isNull():
                icon = QIcon(pixmap)
                icon_data = {'icon': icon, 'bytes': icon_bytes}
                self.icon_cache.add(url_, icon_data)

        if icon_data:
            for pkg in self.window.pkgs:
                if pkg.table_index == table_idx:
                    self._update_icon(self.cellWidget(table_idx, 0), icon_data['icon'])

                    if pkg.model.supports_disk_cache() and pkg.model.get_disk_icon_path() and icon_data['bytes']:
                        if not icon_was_cached or not os.path.exists(pkg.model.get_disk_icon_path()):
                            self.window.manager.cache_to_disk(pkg=pkg.model, icon_bytes=icon_data['bytes'],
                                                              only_icon=True)

    def update_packages(self, pkgs: List[PackageView], update_check_enabled: bool = True):
        self.setRowCount(0)  # removes the overwrite effect when updates the table
        self.setEnabled(True)

        if pkgs:
            screen_width = get_current_screen_geometry(self.parent()).width()
            self.setColumnCount(self.COL_NUMBER if update_check_enabled else self.COL_NUMBER - 1)
            self.setRowCount(len(pkgs))

            file_downloader_defined = False

            for idx, pkg in enumerate(pkgs):
                pkg.table_index = idx

                if self.download_icons and pkg.model.status == PackageStatus.READY and pkg.model.icon_url \
                        and RE_URL.match(pkg.model.icon_url):
                    if not file_downloader_defined:
                        self._setup_file_downloader()
                        file_downloader_defined = True

                    self.file_downloader.get(pkg.model.icon_url, idx)

                self._update_row(pkg, screen_width, update_check_enabled)

            self.scrollToTop()

    def _update_row(self, pkg: PackageView, screen_width: int,
                    update_check_enabled: bool = True, change_update_col: bool = True):
        self._set_col_icon(0, pkg)
        self._set_col_name(1, pkg, screen_width)
        self._set_col_version(2, pkg, screen_width)
        self._set_col_description(3, pkg, screen_width)
        self._set_col_publisher(4, pkg, screen_width)
        self._set_col_type(5, pkg)
        self._set_col_installed(6, pkg)
        self._set_col_actions(7, pkg)

        if change_update_col and update_check_enabled:
            if pkg.model.installed and not pkg.model.is_update_ignored() and pkg.model.update:
                col_update = QCustomToolbar()
                col_update.add_space()
                col_update.add_widget(UpgradeToggleButton(pkg=pkg,
                                                          root=self.window,
                                                          i18n=self.i18n,
                                                          checked=pkg.update_checked if pkg.model.can_be_updated() else False,
                                                          clickable=pkg.model.can_be_updated()))
                col_update.add_space()
            else:
                col_update = QLabel()

            self.setCellWidget(pkg.table_index, 8, col_update)

    def _gen_row_button(self, text: str, name: str, callback, tip: Optional[str] = None) -> QToolButton:
        col_bt = QToolButton()
        col_bt.setProperty('text_only', 'true')
        col_bt.setObjectName(name)
        col_bt.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        col_bt.setText(text)
        col_bt.clicked.connect(callback)

        if tip:
            col_bt.setToolTip(tip)

        return col_bt

    def _set_col_installed(self, col: int, pkg: PackageView):
        toolbar = QCustomToolbar()
        toolbar.add_space()

        if pkg.model.installed:
            if pkg.model.can_be_uninstalled():
                def uninstall():
                    self._uninstall(pkg)

                item = self._gen_row_button(text=self.i18n['uninstall'].capitalize(),
                                            name='bt_uninstall',
                                            callback=uninstall,
                                            tip=self.i18n['manage_window.bt_uninstall.tip'])
            else:
                item = None

        elif pkg.model.can_be_installed():
            def install():
                self._install_app(pkg)

            item = self._gen_row_button(text=self.i18n['install'].capitalize(),
                                        name='bt_install',
                                        callback=install,
                                        tip=self.i18n['manage_window.bt_install.tip'])
        else:
            item = None

        toolbar.add_widget(item)
        toolbar.add_space()
        self.setCellWidget(pkg.table_index, col, toolbar)

    def _set_col_type(self, col: int, pkg: PackageView):
        icon_data = self.cache_type_icon.get(pkg.model.get_type())

        if icon_data is None:
            icon = QIcon(pkg.model.get_type_icon_path())
            pixmap = icon.pixmap(self._get_icon_size(icon))
            icon_data = {'px': pixmap, 'tip': '{}: {}'.format(self.i18n['type'], pkg.get_type_label())}
            self.cache_type_icon[pkg.model.get_type()] = icon_data

        col_type_icon = QLabel()
        col_type_icon.setProperty('icon', 'true')
        col_type_icon.setSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Preferred)
        col_type_icon.setPixmap(icon_data['px'])
        col_type_icon.setToolTip(icon_data['tip'])
        self.setCellWidget(pkg.table_index, col, col_type_icon)

    def _set_col_version(self, col: int, pkg: PackageView, screen_width: int):
        label_version = QLabel(str(pkg.model.version if pkg.model.version else '?'))
        label_version.setObjectName('app_version')
        label_version.setAlignment(Qt.AlignmentFlag.AlignCenter)

        item = QWidget()
        item.setProperty('container', 'true')
        item.setLayout(QHBoxLayout())
        item.layout().addWidget(label_version)

        if pkg.model.version:
            tooltip = self.i18n['version.installed'] if pkg.model.installed else self.i18n['version']
        else:
            tooltip = self.i18n['version.unknown']

        if pkg.model.installed and pkg.model.update and not pkg.model.is_update_ignored():
            label_version.setProperty('update', 'true')
            tooltip = pkg.model.get_update_tip() or self.i18n['version.installed_outdated']

        if pkg.model.installed and pkg.model.is_update_ignored():
            label_version.setProperty('ignored', 'true')
            tooltip = self.i18n['version.updates_ignored']

        if pkg.model.installed and pkg.model.update and not pkg.model.is_update_ignored() and pkg.model.version and pkg.model.latest_version and pkg.model.version != pkg.model.latest_version:
            tooltip = f"{tooltip} ({self.i18n['version.installed']}: {pkg.model.version}  |  " \
                      f"{self.i18n['version.latest']}: {pkg.model.latest_version})"
            label_version.setText(f"{label_version.text()} → {pkg.model.latest_version}")

            if label_version.sizeHint().width() / screen_width > 0.22:
                label_version.setText(pkg.model.latest_version)

        item.setToolTip(tooltip)
        self.setCellWidget(pkg.table_index, col, item)

    def _read_default_icon(self, pkgv: PackageView):
        icon_path = pkgv.model.get_default_icon_path()
        icon = self.cache_default_icon.get(icon_path)

        if not icon:
            icon = QIcon(icon_path)
            self.cache_default_icon[icon_path] = icon

        return icon

    def _set_col_icon(self, col: int, pkg: PackageView):
        icon_path = pkg.model.get_disk_icon_path()
        if pkg.model.installed and pkg.model.supports_disk_cache() and icon_path:
            if icon_path.startswith('/'):
                if os.path.isfile(icon_path):
                    with open(icon_path, 'rb') as f:
                        icon_bytes = f.read()
                        pixmap = QPixmap()
                        pixmap.loadFromData(icon_bytes)
                        icon = QIcon(pixmap)
                        self.icon_cache.add_non_existing(pkg.model.icon_url, {'icon': icon, 'bytes': icon_bytes})
                else:
                    icon = self._read_default_icon(pkg)
            else:
                try:
                    icon = QIcon.fromTheme(icon_path)

                    if icon.isNull():
                        icon = self._read_default_icon(pkg)
                    elif pkg.model.icon_url:
                        self.icon_cache.add_non_existing(pkg.model.icon_url, {'icon': icon, 'bytes': None})

                except Exception:
                    icon = self._read_default_icon(pkg)

        elif not pkg.model.icon_url:
            icon = self._read_default_icon(pkg)
        else:
            icon_data = self.icon_cache.get(pkg.model.icon_url)
            icon = icon_data['icon'] if icon_data else self._read_default_icon(pkg)

        col_icon = QLabel()
        col_icon.setProperty('icon', 'true')
        col_icon.setSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Preferred)
        self._update_icon(col_icon, icon)
        self.setCellWidget(pkg.table_index, col, col_icon)

    def _set_col_name(self, col: int, pkg: PackageView, screen_width: int):
        col_name = QLabel()
        col_name.setObjectName('app_name')
        col_name.setSizePolicy(QSizePolicy.Policy.MinimumExpanding, QSizePolicy.Policy.Preferred)

        name = pkg.model.get_display_name().strip()
        if name:
            col_name.setToolTip('{}: {}'.format(self.i18n['app.name'].lower(), pkg.model.get_name_tooltip()))
        else:
            name = '...'
            col_name.setToolTip(self.i18n['app.name'].lower())

        col_name.setText(name)
        screen_perc = col_name.sizeHint().width() / screen_width

        if screen_perc > 0.3:
            max_chars = int(len(name) * 0.3 / screen_perc) - 3
            col_name.setText(name[0:max_chars] + '...')

        self.setCellWidget(pkg.table_index, col, col_name)

    def _update_icon(self, label: QLabel, icon: QIcon):
        if label is not None:
            label.setFixedSize(self.CARD_ICON_SIZE + QSize(8, 8))
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setPixmap(icon.pixmap(self.CARD_ICON_SIZE))

    def _get_icon_size(self, icon: QIcon) -> QSize:
        sizes = icon.availableSizes()
        return sizes[-1] if sizes else self.DEFAULT_ICON_SIZE

    def _set_col_description(self, col: int, pkg: PackageView, screen_width: int):
        item = QLabel()
        item.setObjectName('app_description')

        if pkg.model.description is not None or not pkg.model.is_application() or pkg.model.status == PackageStatus.READY:
            desc = pkg.model.description.split('\n')[0] if pkg.model.description else pkg.model.description
        else:
            desc = '...'

        if desc and desc != '...':
            desc = strip_html(desc)

        item.setText(desc)

        current_width_perc = item.sizeHint().width() / screen_width
        if current_width_perc > 0.4:
            max_width = int(len(desc) * 0.4 / current_width_perc) - 3
            desc = desc[0:max_width] + '...'
            item.setText(desc)

        if pkg.model.description:
            item.setToolTip(pkg.model.description)

        self.setCellWidget(pkg.table_index, col, item)

    def _set_col_publisher(self, col: int, pkg: PackageView, screen_width: int):
        item = QToolBar()

        publisher = pkg.model.get_publisher()
        full_publisher = None

        lb_name = QLabel()
        lb_name.setObjectName('app_publisher')

        if publisher:
            publisher = publisher.strip()
            full_publisher = publisher

            if publisher:
                lb_name.setText(publisher)
                screen_perc = lb_name.sizeHint().width() / screen_width

                if screen_perc > 0.12:
                    max_chars = int(len(publisher) * 0.12 / screen_perc) - 3
                    publisher = publisher[0: max_chars] + '...'
                    lb_name.setText(publisher)

        if not publisher:
            if not pkg.model.installed:
                lb_name.setProperty('publisher_known', 'false')

            publisher = self.i18n['unknown']

        lb_name.setText(f'  {publisher}')
        item.addWidget(lb_name)

        if publisher and full_publisher:
            lb_name.setToolTip(
                self.i18n['publisher'].capitalize() + ((': ' + full_publisher) if full_publisher else ''))

            if pkg.model.is_trustable():
                lb_verified = QLabel()
                lb_verified.setObjectName('icon_publisher_verified')
                lb_verified.setCursor(QCursor(Qt.CursorShape.WhatsThisCursor))
                lb_verified.setToolTip(self.i18n['publisher.verified'].capitalize())
                item.addWidget(lb_verified)
            else:
                lb_name.setText(lb_name.text() + "   ")

        self.setCellWidget(pkg.table_index, col, item)

    def _set_col_actions(self, col: int, pkg: PackageView):
        toolbar = QCustomToolbar()
        toolbar.setObjectName('app_actions')
        toolbar.add_space()

        if pkg.model.installed:
            def run():
                self.window.begin_launch_package(pkg)

            bt = IconButton(i18n=self.i18n, action=run, tooltip=self.i18n['action.run.tooltip'])
            bt.setObjectName('app_run')

            if not pkg.model.can_be_run():
                bt.setEnabled(False)
                bt.setProperty('_enabled', 'false')

            toolbar.layout().addWidget(bt)

        settings = self.has_any_settings(pkg)

        tweaks_action = next((a for a in pkg.model.get_custom_actions() or ()
                              if a.manager_method == 'configure_tweaks'), None) if pkg.model.installed else None
        if tweaks_action:  # app specific workarounds: a button of their own, like in EasyFlatpak
            def show_tweaks():
                self.window.begin_execute_custom_action(pkg, tweaks_action)

            bt = IconButton(i18n=self.i18n, action=show_tweaks, tooltip=self.i18n[tweaks_action.i18n_label_key])
            bt.setObjectName('app_tweaks')
            bt.setIcon(QIcon(resource.get_path('img/tweaks.svg')))
            toolbar.layout().addWidget(bt)

        if pkg.model.installed:
            def handle_custom_actions():
                self.show_pkg_actions(pkg)

            bt = IconButton(i18n=self.i18n, action=handle_custom_actions, tooltip=self.i18n['action.settings.tooltip'])
            bt.setObjectName('app_actions')
            bt.setEnabled(bool(settings))
            toolbar.layout().addWidget(bt)

        if not pkg.model.installed:
            def show_screenshots():
                self.window.begin_show_screenshots(pkg)

            bt = IconButton(i18n=self.i18n, action=show_screenshots,
                            tooltip=self.i18n['action.screenshots.tooltip'])
            bt.setObjectName('app_screenshots')

            if not pkg.model.has_screenshots():
                bt.setEnabled(False)
                bt.setProperty('_enabled', 'false')

            toolbar.layout().addWidget(bt)

        def show_info():
            self.window.begin_show_info(pkg)

        bt = IconButton(i18n=self.i18n, action=show_info, tooltip=self.i18n['action.info.tooltip'])
        bt.setObjectName('app_info')
        bt.setEnabled(bool(pkg.model.has_info()))
        toolbar.layout().addWidget(bt)

        self.setCellWidget(pkg.table_index, col, toolbar)

    def change_headers_policy(self, policy: QHeaderView = QHeaderView.ResizeMode.ResizeToContents, maximized: bool = False):
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)  # a single card column
        return
        header_horizontal = self.horizontalHeader()
        for i in range(self.columnCount()):
            if maximized:
                if i in (2, 3):
                    header_horizontal.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
                else:
                    header_horizontal.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
            else:
                header_horizontal.setSectionResizeMode(i, policy)

    def get_width(self):
        # the cards stretch: the width the widest card needs
        widths = [c.sizeHint().width() for c in self._cards.values()]
        return max(widths) if widths else reduce(operator.add, [self.columnWidth(i) for i in range(self.columnCount())])

    def _setup_file_downloader(self, max_workers: int = 50, max_downloads: int = -1) -> None:
        self.file_downloader = URLFileDownloader(logger=self.logger,
                                                 max_workers=max_workers,
                                                 max_downloads=max_downloads,
                                                 parent=self)
        self.file_downloader.signal_downloaded.connect(self._update_pkg_icon)
        self.file_downloader.start()

    def stop_file_downloader(self, wait: bool = False) -> None:
        if self.file_downloader:
            self.file_downloader.stop()

            if wait:
                self.file_downloader.wait()
