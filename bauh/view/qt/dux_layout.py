"""
Experimental layout inspired by Dux Software Depot: a header card, icon tabs (updates / installed / search),
a pill search field, type chips and a primary 'update all' button. It only rearranges the widgets ManageWindow
already creates, so every existing behaviour (and its show/hide rules) keeps working.
"""
import html
import os
import configparser
import json
from typing import Optional, List

from PyQt6.QtCore import Qt, QSize, QRect, QPoint, QRectF, QObject, QEvent
from PyQt6.QtGui import QIcon, QCursor, QColor, QPainter, QFont, QPainterPath, QPalette
from PyQt6.QtWidgets import QWidget, QFrame, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, \
    QSizePolicy, QApplication, QLayout, QButtonGroup, QAbstractButton

from bauh import __app_name__
from bauh.view.qt.apps_table import native_buttons
from bauh.view.util import resource

TAB_UPDATES, TAB_INSTALLED, TAB_SEARCH = range(3)
IMAGE_INFO_FILE = '/usr/share/ublue-os/image-info.json'
OS_RELEASE_FILE = '/etc/os-release'


def _pretty_image_id(image_id: str) -> str:
    """ 'aurora-dx' -> 'Aurora DX', 'bazzite-deck-nvidia' -> 'Bazzite Deck Nvidia' """
    return ' '.join(p.upper() if len(p) <= 3 else p.capitalize() for p in image_id.replace('_', '-').split('-') if p)


def read_system_image_name() -> Optional[str]:
    """ the name of the installed system image (e.g. 'Aurora DX'), None when it is not known """
    try:
        with open(IMAGE_INFO_FILE) as f:
            image = (json.load(f) or {}).get('image-name')

        if image:
            return _pretty_image_id(image)
    except (OSError, ValueError):
        pass

    try:
        with open(OS_RELEASE_FILE) as f:
            fields = dict(line.strip().split('=', 1) for line in f if '=' in line)
    except OSError:
        return None

    image = fields.get('IMAGE_ID', '').strip('"')
    return _pretty_image_id(image) if image else (fields.get('NAME', '').strip('"') or None)


def _icons_dir() -> str:
    dark = QApplication.palette().window().color().lightness() < 128
    return resource.get_path(f"style/{'darcula' if dark else 'light'}/img")


def _mix(color: QColor, other: QColor, ratio: float) -> QColor:
    return QColor(*(round(a + (b - a) * ratio) for a, b in zip(color.getRgb()[:3], other.getRgb()[:3])))


def _readable_on(background: QColor, preferred: Optional[QColor] = None) -> QColor:
    def lum(c: QColor) -> float:
        lin = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in (x / 255 for x in c.getRgb()[:3])]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    def contrast(a: QColor, b: QColor) -> float:
        hi, lo = sorted((lum(a), lum(b)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)

    if preferred is not None and contrast(preferred, background) >= 3:
        return preferred

    white, black = QColor('white'), QColor('black')
    return white if contrast(white, background) >= contrast(black, background) else black


def dux_colors() -> dict:
    """ the Dux palette derived from the application palette (the Plasma color scheme with the 'plasma' theme) """
    pal = QApplication.palette()
    window, text = pal.color(QPalette.ColorRole.Window), pal.color(QPalette.ColorRole.WindowText)
    accent = pal.color(QPalette.ColorRole.Highlight)
    chip = _mix(window, accent, 0.3)
    return {'window': window, 'text': text, 'accent': accent,
            'accent_text': _readable_on(accent, pal.color(QPalette.ColorRole.HighlightedText)),
            'accent_soft': _mix(window, accent, 0.2), 'chip': chip, 'chip_text': _readable_on(chip, text),
            'border': _mix(window, text, 0.25)}


def chip_colors(checked: bool):
    c = dux_colors()
    return (c['accent'], c['accent_text']) if checked else (c['chip'], c['chip_text'])


def accent_colors(checked: bool):
    c = dux_colors()
    return c['accent'], c['accent_text']


def distro_logo_sources() -> List[str]:
    """
    the logo of the distribution, in the order KDE's 'About this System' uses: kcm-about-distrorc's LogoPath,
    'distributor-logo' (e.g. Aurora's), then os-release's LOGO ('fedora-logo-icon' on Fedora based images).
    Absolute paths (only existing files) and icon theme names.
    """
    first, names, paths = [], [], []

    try:
        about = configparser.ConfigParser(interpolation=None, strict=False)
        about.read('/etc/xdg/kcm-about-distrorc')
        logo_path = about.get('General', 'LogoPath', fallback=None)

        if logo_path:
            first.append(logo_path)
    except configparser.Error:
        pass

    names.append('distributor-logo')
    paths.append('/usr/share/icons/hicolor/scalable/distributor-logo.svg')

    try:
        with open(OS_RELEASE_FILE) as f:
            fields = dict(line.strip().split('=', 1) for line in f if '=' in line)

        if fields.get('LOGO'):
            logo = fields['LOGO'].strip('"')
            names.append(logo)
            paths.extend(f'/usr/share/pixmaps/{logo}.{ext}' for ext in ('svg', 'png'))
    except OSError:
        pass

    return [*(p for p in first if os.path.isfile(p)), *names, *(p for p in paths if os.path.isfile(p))]


def read_distro_logo(fallback: QIcon) -> QIcon:
    for source in distro_logo_sources():
        icon = QIcon(source) if source.startswith('/') else QIcon.fromTheme(source)

        if not icon.isNull():
            return icon

    return fallback


CORNER_RADIUS = 12  # header card, package cards and search field


class RoundedFieldFrame(QObject):
    """ paints the search field container as a rounded box like the cards (its children are transparent) """

    def __init__(self, container: QWidget, field: QWidget):
        super(RoundedFieldFrame, self).__init__(container)
        self.container = container
        self.field = field
        container.installEventFilter(self)
        field.installEventFilter(self)

    def eventFilter(self, obj, event) -> bool:
        if obj is self.field:
            if event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
                self.container.update()

            return False

        if event.type() == QEvent.Type.Paint:
            c = dux_colors()
            painter = QPainter(self.container)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect = QRectF(self.container.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            path = QPainterPath()
            path.addRoundedRect(rect, CORNER_RADIUS, CORNER_RADIUS)
            painter.fillPath(path, _mix(c['window'], c['text'], 0.09))
            painter.setPen(c['accent'] if self.field.hasFocus() else _mix(c['window'], c['text'], 0.18))
            painter.drawPath(path)
            painter.end()
            return True

        return False


class TabButton(QAbstractButton):
    """
    A tab drawn by bauh itself (icon over the text, accent underline when checked), the same with every Qt style:
    only its colors follow the palette
    """

    def __init__(self, icon: QIcon, text: str):
        super(TabButton, self).__init__()
        self.setIcon(icon)
        self.setText(text)
        self.setCheckable(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.icon_size = QSize(20, 20)

    def _font(self) -> QFont:
        font = QFont(self.font())
        font.setBold(self.isChecked())
        return font

    def sizeHint(self) -> QSize:
        metrics = self.fontMetrics()
        return QSize(metrics.horizontalAdvance(self.text()) + 32, self.icon_size.height() + metrics.height() + 20)

    def minimumSizeHint(self) -> QSize:
        return QSize(60, self.sizeHint().height())

    def paintEvent(self, event):
        c = dux_colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect()

        if self.underMouse() and not self.isChecked():
            path = QPainterPath()
            path.addRoundedRect(QRectF(rect.adjusted(2, 0, -2, 0)), 8, 8)
            painter.fillPath(path, c['accent_soft'])

        painter.fillRect(QRect(rect.left(), rect.bottom(), rect.width(), 1), c['border'])

        if self.isChecked():
            painter.fillRect(QRect(rect.left(), rect.bottom() - 2, rect.width(), 3), c['accent'])

        mode = QIcon.Mode.Normal if self.isEnabled() else QIcon.Mode.Disabled
        icon_rect = QRect(rect.center().x() - self.icon_size.width() // 2, rect.top() + 6,
                          self.icon_size.width(), self.icon_size.height())
        self.icon().paint(painter, icon_rect, Qt.AlignmentFlag.AlignCenter, mode)

        painter.setFont(self._font())
        painter.setPen(c['accent'] if self.isChecked() else c['text'])
        text_rect = QRect(rect.left(), icon_rect.bottom() + 2, rect.width(), rect.bottom() - icon_rect.bottom() - 4)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, self.text())
        painter.end()


class FlowLayout(QLayout):
    """ lays the widgets out in rows, wrapping them when the row is full (Qt's 'Flow Layout' example) """

    def __init__(self, spacing: int = 6):
        super(FlowLayout, self).__init__()
        self.items = []
        self.setSpacing(spacing)
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self.items.append(item)

    def count(self):
        return len(self.items)

    def itemAt(self, idx):
        return self.items[idx] if 0 <= idx < len(self.items) else None

    def takeAt(self, idx):
        return self.items.pop(idx) if 0 <= idx < len(self.items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._do_layout(QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super(FlowLayout, self).setGeometry(rect)
        self._do_layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()

        for item in self.items:
            size = size.expandedTo(item.minimumSize())

        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        x, y, line_height = rect.x(), rect.y(), 0

        for item in self.items:
            hint = item.sizeHint()
            next_x = x + hint.width() + self.spacing()

            if next_x - self.spacing() > rect.right() and line_height > 0:
                x, y = rect.x(), y + line_height + self.spacing()
                next_x, line_height = x + hint.width() + self.spacing(), 0

            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))

            x, line_height = next_x, max(line_height, hint.height())

        return y + line_height - rect.y()


class DuxLayout:

    def __init__(self, window):
        self.window = window
        self.i18n = window.i18n
        self.pending_updates_tab: Optional[bool] = None
        self.image_name = read_system_image_name() or __app_name__
        self.image_update = False  # known only when the installed packages are listed (the 'ujust' gem)
        self.chips: List[QPushButton] = []

        # widgets replaced by the tabs/chips: still alive (the window logic reads and toggles them), never shown
        self.holder = QWidget(window)
        self.holder.setLayout(QHBoxLayout())
        self.holder.hide()

        window.table_apps.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Expanding)
        self._build_header()
        self._build_tabs()
        self._restyle_search()
        self._build_chips()
        self._move_upgrade_button()

    # ---------------------------------------------------------------- building
    def _build_header(self):
        w = self.window
        self.header = QFrame()
        self.header.setObjectName('header_card')
        self.header.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        layout = QHBoxLayout(self.header)
        layout.setContentsMargins(14, 10, 10, 10)
        layout.setSpacing(12)

        logo = QLabel()
        logo.setPixmap(read_distro_logo(w.icon_app).pixmap(QSize(40, 40)))
        layout.addWidget(logo)

        texts = QVBoxLayout()
        texts.setSpacing(0)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        self.title = QLabel()
        self.title.setObjectName('header_title')
        self.title.setTextFormat(Qt.TextFormat.RichText)
        title_row.addWidget(self.title)
        self._update_title()
        self.badge = QLabel()
        self.badge.setObjectName('header_badge')
        self.badge.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.badge.hide()
        title_row.addWidget(self.badge)
        title_row.addStretch(1)
        texts.addLayout(title_row)
        self.subtitle = QLabel()
        self.subtitle.setObjectName('header_subtitle')
        texts.addWidget(self.subtitle)
        layout.addLayout(texts, 1)

        # the refresh button and the lower icon buttons (suggestions, themes, settings...) move to the header
        bt_refresh = w.findChild(QPushButton, 'bt_refresh')
        if bt_refresh:
            bt_refresh.setText('')
            bt_refresh.setMinimumWidth(0)
            bt_refresh.setMaximumWidth(16777215)
            bt_refresh.setFixedSize(34, 34)
            layout.addWidget(bt_refresh)

        bottom = w.container_bottom.layout()
        for idx in reversed(range(bottom.count())):
            widget = bottom.itemAt(idx).widget()

            if widget and widget.objectName() in ('suggestions', 'themes', 'custom_actions', 'settings', 'about'):
                bottom.removeWidget(widget)

        bt_themes = w.findChild(QWidget, 'themes')
        if bt_themes:  # the theme is chosen in the settings ('Interface' tab)
            self.holder.layout().addWidget(bt_themes)

        for name in ('suggestions', 'custom_actions', 'settings', 'about'):
            widget = w.container_bottom.findChild(QWidget, name) or w.findChild(QWidget, name)

            if widget:
                layout.addWidget(widget)

        w.layout.insertWidget(0, self.header)

    def _build_tabs(self):
        w = self.window
        icons = _icons_dir()
        self.tabs_row = QFrame()
        self.tabs_row.setObjectName('main_tabs')
        self.tabs_row.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.tabs_row.setLayout(QHBoxLayout())
        self.tabs_row.layout().setContentsMargins(0, 0, 0, 0)
        self.tabs_row.layout().setSpacing(0)
        self.tab_group = QButtonGroup(self.tabs_row)
        self.tab_group.setExclusive(True)
        self.tab_buttons: List[TabButton] = []

        for idx, (icon, label) in enumerate(((f'{icons}/update.svg', self.i18n['updates'].capitalize()),
                                             (f'{icons}/installed.svg', self.i18n['dux.tab.installed']),
                                             (f'{icons}/search.svg', self.i18n['dux.tab.search']))):
            bt = TabButton(QIcon(icon), label)
            self.tab_group.addButton(bt, idx)
            self.tabs_row.layout().addWidget(bt)
            self.tab_buttons.append(bt)

        self.tab_buttons[TAB_INSTALLED].setChecked(True)
        self.tab_group.idClicked.connect(self._tab_changed)
        w.layout.insertWidget(1, self.tabs_row)

        # the tabs replace the 'updates' check box and the 'installed' button
        self.holder.layout().addWidget(w.check_updates)
        bt_installed = w.findChild(QPushButton, 'bt_installed')
        if bt_installed:
            self.holder.layout().addWidget(bt_installed)

    def _restyle_search(self):
        w = self.window
        bar = w.toolbar_status
        w.search_bar.setObjectName('search_main')
        w.search_bar.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        w.search_bar.inp_search.setPlaceholderText(self.i18n['dux.search.placeholder'])
        w.search_bar.setMinimumHeight(34)
        self.search_frame = RoundedFieldFrame(w.search_bar, w.search_bar.inp_search)  # rounded like the cards
        w.search_bar.search_button.setFlat(True)  # an icon inside the field, like KDE search fields
        native_buttons().apply(w.search_bar.search_button)

        for action in bar.actions():  # drops the spacers around the search field: it takes the whole row
            widget = bar.widgetForAction(action)

            if widget not in (w.search_bar, w.label_status):
                action.setVisible(False)

    def _build_chips(self):
        w = self.window
        self.chips_row = QWidget()
        self.chips_row.setObjectName('type_chips')
        self.chips_row.setLayout(FlowLayout(spacing=6))
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.chips_row.setSizePolicy(policy)
        self.chips_row.hide()
        w.layout.insertWidget(w.layout.indexOf(w.toolbar_status) + 1, self.chips_row)
        self.holder.layout().addWidget(w.combo_filter_type)  # the chips replace the types combo box
        self.holder.layout().addWidget(w.combo_categories)  # no category filter in this layout

    def _move_upgrade_button(self):
        w = self.window
        bt = w.bt_upgrade
        bt.setMinimumWidth(0)
        bt.setMaximumWidth(16777215)
        w.toolbar_filters.layout().removeWidget(bt)
        w.container_bottom.layout().addWidget(bt)
        native_buttons().apply(bt, colors=accent_colors)

    def _update_title(self):
        title = html.escape(self.image_name)

        if self.image_update:
            accent = QApplication.palette().highlight().color().name()
            notice = html.escape(self.i18n['dux.image_update'])
            title += f' <span style="font-size: 10pt; font-weight: bold; color: {accent};">- {notice}</span>'

        self.title.setText(title)

        if self.image_update:
            self.badge.hide()

    # ---------------------------------------------------------------- behaviour
    def _tab_changed(self, idx: int):
        w = self.window

        if idx == TAB_SEARCH:
            w.search_bar.setFocus()
            return

        want_updates = idx == TAB_UPDATES

        if w.search_performed or w.suggestions_requested:  # back from a search: reload the installed packages
            self.pending_updates_tab = want_updates
            w._begin_loading_installed()
        else:
            w.check_updates.setChecked(want_updates)

    def _select_tab(self, idx: int):
        if not self.tab_buttons[idx].isChecked():
            self.tab_buttons[idx].setChecked(True)  # 'idClicked' only fires on user clicks

    def refresh(self):
        """ called whenever the table changes: syncs the tabs, the header and the chips with the window state """
        w = self.window
        searching = w.search_performed or w.suggestions_requested

        if not searching and self.pending_updates_tab is not None:
            pending, self.pending_updates_tab = self.pending_updates_tab, None

            if w.check_updates.isChecked() != pending:
                w.check_updates.setChecked(pending)  # filters again: refresh() runs once more

        if searching:
            self._select_tab(TAB_SEARCH)
        else:
            self._select_tab(TAB_UPDATES if w.check_updates.isChecked() else TAB_INSTALLED)
            updates = sum(1 for p in w.pkgs_available
                          if p.model.installed and p.model.update and not p.model.is_update_ignored())
            image_update = any(p.model.get_type() == 'ujust_system' and p.model.update for p in w.pkgs_available)

            if image_update != self.image_update:
                self.image_update = image_update
                self._update_title()
            self.tab_buttons[TAB_UPDATES].setText(self.i18n['updates'].capitalize() + (f'  ·  {updates}' if updates else ''))
            self.badge.setText(self.i18n['dux.badge.new'].format(updates))
            # the image update notice needs the room: the count is in the subtitle anyway
            self.badge.setVisible(updates > 0 and not self.image_update)
            status = self.i18n['dux.status.updates'].format(updates) if updates else self.i18n['dux.status.up_to_date']
            self.subtitle.setText(f"{status}  ·  {self.i18n['dux.status.installed'].format(len(w.pkgs_available))}")

        self.refresh_chips()

    def refresh_chips(self):
        w = self.window
        combo = w.combo_filter_type
        layout = self.chips_row.layout()

        for chip in self.chips:
            layout.removeWidget(chip)
            chip.deleteLater()

        self.chips = []


        if combo.count() <= 2 or combo.isHidden():
            self.chips_row.hide()
            return

        for idx in range(combo.count()):
            chip = QPushButton(self.i18n['dux.chip.all'] if idx == 0 else combo.itemText(idx))
            chip.setProperty('chip', 'true')
            chip.setCheckable(True)
            chip.setChecked(idx == combo.currentIndex())
            chip.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

            if idx > 0:
                chip.setIcon(combo.itemIcon(idx))

            chip.clicked.connect(lambda _, i=idx: self._chip_clicked(i))
            native_buttons().apply(chip, colors=chip_colors)
            layout.addWidget(chip)
            self.chips.append(chip)

        self.chips_row.show()
        self.chips_row.updateGeometry()

    def _chip_clicked(self, idx: int):
        combo = self.window.combo_filter_type
        combo.setCurrentIndex(idx)

        for i, chip in enumerate(self.chips):
            chip.setChecked(i == idx)

        self.window._handle_type_filter(idx)
