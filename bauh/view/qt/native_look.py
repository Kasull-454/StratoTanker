"""
Draws some widgets with the system Qt style (e.g. Breeze, Klassy, Kvantum) even though the application has a style sheet.

Once a style sheet rule sets a border, a background or a padding on a widget, Qt stops using the platform style
for it, and style sheet rules cannot be 'unset'. These event filters paint the widget again with the application
style (see base_style).
"""
import traceback

from PyQt6 import sip
from PyQt6.QtCore import QObject, QEvent, Qt, QRect, QPoint
from PyQt6.QtGui import QPainter, QPalette, QIcon
from typing import Optional

from PyQt6.QtWidgets import QApplication, QStyle, QStyleOptionToolButton, QStyleOptionButton, QToolButton, \
    QPushButton, QWidget, QStyleOptionFrame, QLineEdit, QStyleFactory

_base_style: Optional[QStyle] = None


def base_style() -> QStyle:
    """
    the system style without the style sheet: with an application style sheet QApplication.style() is a
    'QStyleSheetStyle' proxy that keeps applying the style sheet rules, so a new instance of the configured style
    (e.g. 'klassy', stored by bauh.context as the 'qt_style' property) is used instead
    """
    global _base_style
    if _base_style is None:
        app = QApplication.instance()
        name = app.property('qt_style') if app else None
        _base_style = (QStyleFactory.create(name) if name else None) or QStyleFactory.create('fusion')

    return _base_style


def follows_palette() -> bool:
    """
    False for styles drawing their own theme graphics (Kvantum): they ignore the palette colors, or worse draw a
    flat box when a button palette differs from theirs. Custom colors are then replaced by the 'checked' look.
    """
    app = QApplication.instance()
    return (app.property('qt_style') if app else '') != 'kvantum'


def _system_palette(opt) -> QPalette:
    """
    for Kvantum, the application palette without the colors the style sheet put in the widget palette (a button
    palette different from the theme one makes it draw a flat box). Other styles keep the widget palette.
    """
    if follows_palette():
        return opt.palette

    pal = QPalette(QApplication.palette())
    pal.setCurrentColorGroup(opt.palette.currentColorGroup())
    return pal


def native_height(button: QPushButton) -> int:
    """ the height the system style gives to a plain button with this text """
    opt = QStyleOptionButton()
    button.initStyleOption(opt)
    text = button.fontMetrics().size(0, button.text() or 'X')
    return base_style().sizeFromContents(QStyle.ContentsType.CT_PushButton, opt, text, None).height()


class NativeButtons(QObject):
    """ paints QToolButton and QPushButton instances with the system style """

    def __init__(self):
        super(NativeButtons, self).__init__()
        self._stand_ins = {}

    def _target(self, obj: QWidget) -> QWidget:
        """
        the widget given to the style. Kvantum draws flat buttons for widgets styled by a style sheet or inside an
        item view (the package rows), and smaller corners when the widget looks too small for its text (bauh's
        buttons have a small padding): so it gets a large, never shown, parentless button of the same kind instead.
        The drawing only uses the style option.
        """
        if follows_palette():
            return obj

        kind = QToolButton if isinstance(obj, QToolButton) else QPushButton

        if kind not in self._stand_ins:
            stand_in = kind()
            stand_in.resize(4000, 400)  # only checked for 'enough space for the text'
            self._stand_ins[kind] = stand_in

        return self._stand_ins[kind]

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.Paint:
            return False

        try:
            return self._paint(obj)
        except Exception:
            # an exception escaping a Qt virtual method aborts the whole application: Qt paints the button instead
            traceback.print_exc()
            obj.removeEventFilter(self)
            return False

    def _paint(self, obj: QObject) -> bool:
        style = base_style()
        painter = QPainter(obj)

        try:
            if isinstance(obj, QToolButton):
                opt = QStyleOptionToolButton()
                obj.initStyleOption(opt)
                opt.palette = _system_palette(opt)

                if obj.__class__.__name__ == 'UpgradeToggleButton' and obj.isEnabled():
                    # bauh's toggle is 'checked' when the package is left out: drawn 'on' when it will be upgraded
                    on = not obj.isChecked()
                    opt.state &= ~(QStyle.StateFlag.State_On | QStyle.StateFlag.State_Sunken)
                    opt.state |= QStyle.StateFlag.State_On if on else QStyle.StateFlag.State_Off

                icon = None
                if not follows_palette() and opt.toolButtonStyle == Qt.ToolButtonStyle.ToolButtonIconOnly \
                        and not opt.icon.isNull():
                    # Kvantum leaves out the icon when the theme margins do not fit the (small) bauh button
                    icon = QIcon(opt.icon)  # a copy: opt.icon is a reference to the option member
                    opt.icon = QIcon()

                style.drawComplexControl(QStyle.ComplexControl.CC_ToolButton, opt, painter, self._target(obj))

                if icon is not None:
                    size = opt.iconSize
                    rect = QRect(QPoint(0, 0), size)
                    rect.moveCenter(obj.rect().center())
                    mode = QIcon.Mode.Normal if obj.isEnabled() else QIcon.Mode.Disabled
                    state = QIcon.State.On if obj.isChecked() else QIcon.State.Off
                    icon.paint(painter, rect, Qt.AlignmentFlag.AlignCenter, mode, state)

                return True

            if isinstance(obj, QPushButton):
                opt = QStyleOptionButton()
                obj.initStyleOption(opt)
                opt.palette = _system_palette(opt)
                colors = getattr(obj, 'native_colors', None)

                if colors and obj.isEnabled() and not follows_palette():
                    # the style's own 'checked' look stands for the custom colors (an accent button is always 'on')
                    on = obj.isChecked() or not obj.isCheckable()
                    opt.state &= ~(QStyle.StateFlag.State_On | QStyle.StateFlag.State_Off)
                    opt.state |= QStyle.StateFlag.State_On if on else QStyle.StateFlag.State_Off
                elif colors and obj.isEnabled():
                    # the system style shape with custom colors: the checked state is shown by the colors only
                    bg, fg = colors(obj.isChecked())
                    opt.state &= ~(QStyle.StateFlag.State_On | QStyle.StateFlag.State_Sunken)
                    opt.palette = QPalette(opt.palette)

                    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
                        opt.palette.setColor(group, QPalette.ColorRole.Button, bg)
                        opt.palette.setColor(group, QPalette.ColorRole.ButtonText, fg)

                style.drawControl(QStyle.ControlElement.CE_PushButton, opt, painter, self._target(obj))
                return True
        finally:
            painter.end()

        return False

    def apply(self, widget: QWidget, colors=None):
        """
        the widget and its child buttons.
        :param colors: optional function (checked: bool) -> (background QColor, text QColor) for push buttons
        """
        if colors is not None:
            widget.native_colors = colors

        buttons = [widget] if isinstance(widget, (QToolButton, QPushButton)) else []
        buttons.extend(widget.findChildren(QToolButton))
        buttons.extend(widget.findChildren(QPushButton))

        for bt in buttons:
            # PyQt allows the protected 'initStyleOption' only on widgets created from Python (not, e.g., the
            # buttons Qt creates inside its own widgets)
            if not bt.property('native_look') and sip.ispycreated(bt):
                bt.setProperty('native_look', True)

                if isinstance(bt, QPushButton) and not follows_palette():
                    # Kvantum frames need the height of a plain button: they are cut on the smaller bauh buttons
                    bt.setMinimumHeight(native_height(bt))

                bt.installEventFilter(self)
                bt.update()


class NativeFieldFrame(QObject):
    """
    paints the system line edit frame on a container (e.g. QSearchBar): its children are made transparent by the
    style sheet, so the field looks like a native one. 'field' is the line edit that gives the focus state.
    """

    def __init__(self, container: QWidget, field: QLineEdit):
        super(NativeFieldFrame, self).__init__(container)
        self.container = container
        self.field = field
        container.installEventFilter(self)
        field.installEventFilter(self)

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if obj is self.field:
            if event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
                self.container.update()

            return False

        if event.type() == QEvent.Type.Paint:
            style = base_style()
            opt = QStyleOptionFrame()
            opt.initFrom(self.container)
            opt.rect = self.container.rect()
            opt.lineWidth = style.pixelMetric(QStyle.PixelMetric.PM_DefaultFrameWidth, opt, None)
            opt.midLineWidth = 0
            opt.state |= QStyle.StateFlag.State_Sunken

            if self.field.hasFocus():
                opt.state |= QStyle.StateFlag.State_HasFocus

            if self.field.isReadOnly():
                opt.state |= QStyle.StateFlag.State_ReadOnly

            painter = QPainter(self.container)
            # no widget: styles skip the frame of frameless line edits (the inner field has no frame)
            style.drawPrimitive(QStyle.PrimitiveElement.PE_PanelLineEdit, opt, painter, None)
            painter.end()
            return True

        return False
