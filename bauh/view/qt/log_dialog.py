import os
from datetime import datetime
from typing import Optional

from PyQt6.QtCore import QTimer, QSize
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QPlainTextEdit, QPushButton, QLabel, QFileDialog, \
    QApplication

from bauh.view.util.translation import I18n


def read_operation_log(log_file: Optional[str], summary_file: Optional[str], fallback: str = '') -> str:
    """ the full log of an operation: its output followed by its summary (when written) """
    parts = []

    for path in (log_file, summary_file):
        if path and os.path.isfile(path):
            try:
                with open(path, encoding='utf-8', errors='replace') as f:
                    parts.append(f.read().strip())
            except OSError:
                pass

    return '\n\n'.join(p for p in parts if p) or fallback


class LogExportDialog(QDialog):
    """ shows the full log of a failed upgrade with buttons to copy it or save it as a text file """

    def __init__(self, i18n: I18n, log: str, parent=None):
        super(LogExportDialog, self).__init__(parent)
        self.i18n = i18n
        self.log = log
        self.setWindowTitle(i18n['log_export.title'])
        self.setMinimumSize(QSize(720, 480))
        self.setLayout(QVBoxLayout())

        self.text = QPlainTextEdit()
        self.text.setObjectName('log_export_text')
        self.text.setReadOnly(True)
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.text.setPlainText(log)
        self.text.moveCursor(self.text.textCursor().MoveOperation.End)  # errors are at the end
        self.layout().addWidget(self.text)

        self.status = QLabel()
        self.status.setObjectName('log_export_status')
        self.status.setWordWrap(True)
        self.status.hide()
        self.layout().addWidget(self.status)

        buttons = QHBoxLayout()
        self.bt_copy = QPushButton(i18n['log_export.copy'])
        self.bt_copy.clicked.connect(self.copy)
        buttons.addWidget(self.bt_copy)

        self.bt_save = QPushButton(i18n['log_export.save'])
        self.bt_save.clicked.connect(self.save)
        buttons.addWidget(self.bt_save)

        buttons.addStretch(1)
        bt_close = QPushButton(i18n['log_export.close'])
        bt_close.clicked.connect(self.close)
        buttons.addWidget(bt_close)
        self.layout().addLayout(buttons)

    def _show_status(self, text: str):
        self.status.setText(text)
        self.status.show()

    def copy(self):
        QApplication.clipboard().setText(self.log)
        self.bt_copy.setText(self.i18n['log_export.copied'])
        QTimer.singleShot(2000, lambda: self.bt_copy.setText(self.i18n['log_export.copy']))

    def save(self):
        default_name = f"{self.i18n['log_export.file_prefix']}-{datetime.now():%Y-%m-%d_%H%M}.txt"
        path, _ = QFileDialog.getSaveFileName(self, self.i18n['log_export.save'],
                                              os.path.join(os.path.expanduser('~'), default_name),
                                              f"{self.i18n['log_export.file_type']} (*.txt)")

        if not path:
            return

        if not path.lower().endswith('.txt'):
            path += '.txt'

        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(self.log)
        except OSError as e:
            self._show_status(self.i18n['log_export.save_error'].format(e.strerror or str(e)))
            return

        self._show_status(self.i18n['log_export.saved'].format(path))
