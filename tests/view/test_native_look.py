import os
from unittest import TestCase

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt6.QtGui import QPaintEvent
from PyQt6.QtWidgets import QApplication, QDialogButtonBox, QPushButton, QWidget

from bauh.view.qt.native_look import NativeButtons

app = QApplication.instance() or QApplication([])


class NativeButtonsTest(TestCase):

    def test_apply__skips_buttons_created_by_qt(self):
        """ PyQt refuses 'initStyleOption' on them: an exception while painting aborts the application """
        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        python_button = QPushButton('mine', box)
        NativeButtons().apply(box)

        self.assertTrue(python_button.property('native_look'))
        self.assertFalse(box.button(QDialogButtonBox.StandardButton.Ok).property('native_look'))

    def test_paint_error__left_to_qt(self):
        widget = QWidget()
        buttons = NativeButtons()
        buttons._paint = lambda obj: 1 / 0
        widget.installEventFilter(buttons)

        self.assertFalse(buttons.eventFilter(widget, QPaintEvent(widget.rect())))
