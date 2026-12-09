"""
bauh's settings window (Qt widgets) as StratoTanker opens it: an 'Info' tab about the application, the package list
(export / import) in the 'Advanced' tab, the tray icon's start with the session, the GitHub repositories in the AppImage and Flatpak tabs, and no closing of the
whole application when it is closed or saved.
"""
import os
from types import SimpleNamespace
from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel, QPushButton, QHBoxLayout, QFormLayout, QScrollArea, \
    QGroupBox, QLineEdit, QCheckBox, QListWidget, QListWidgetItem, QMessageBox, QDialog, QAbstractItemView

from bauh import __version__
from bauh.api.abstract.view import MessageType
from bauh.commons import github_repos
from bauh.view.kirigami import tray
from bauh.view.kirigami.instance import TRAY, send
from bauh.view.qt import dialog
from bauh.view.qt.components import FormQt
from bauh.view.qt.dialog import ConfirmationDialog
from bauh.view.qt.settings import SettingsWindow
from bauh.view.util.translation import I18n

ICON_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', 'stratotanker.svg')
DESCRIPTION = 'Gestore di applicazioni per sistemi immutabili, costruito su bauh: Flatpak, AppImage, Homebrew, ' \
              'Cargo, KDE Store, ScramJet, rpm-ostree.'
BAUH_URL = 'https://github.com/vinifmor/bauh'


class StratoSettingsWindow(SettingsWindow):

    def __init__(self, manager, i18n: I18n, backend):
        """ :param backend: StratoTanker's backend (the actions started from here run in the main window) """
        super(StratoSettingsWindow, self).__init__(manager=manager, i18n=i18n, window=None)
        self.backend = backend
        self._add_package_list_row()
        self.check_autostart = self._add_autostart_row()

        for kind in github_repos.KINDS:
            page = self._tab_page(f'gem.{kind}')
            panel = page.widget() if isinstance(page, QScrollArea) else None

            if panel and panel.layout():
                panel.layout().addWidget(GithubReposBox(kind, self))

        self.tab_group.addTab(self._new_info_tab(), QIcon.fromTheme('help-about'), 'Info')

    def _tab_page(self, tab_id: str) -> Optional[QWidget]:
        idx = next((i for i, t in enumerate(self.settings_model.tabs) if t.id == tab_id), None)
        return self.tab_group.widget(idx) if idx is not None else None

    def _add_package_list_row(self):
        page = self._tab_page('core.adv')
        form = page.findChild(FormQt) if page else None

        if not form or not isinstance(form.layout(), QFormLayout):
            return

        buttons = QWidget()
        buttons.setLayout(QHBoxLayout())  # side by side, the whole width of the row
        buttons.layout().setContentsMargins(0, 0, 0, 0)

        for text, icon, method in (('Esporta lista', 'document-export', 'export_apps'),
                                   ('Importa lista', 'document-import', 'import_apps')):
            bt = QPushButton(QIcon.fromTheme(icon), text)
            bt.setCursor(Qt.CursorShape.PointingHandCursor)
            bt.setToolTip(self.i18n.get(f"portable.{method.split('_')[0]}.desc", ''))
            bt.clicked.connect(lambda _, m=method: self._run(m))
            buttons.layout().addWidget(bt, 1)

        buttons.layout().setSpacing(bt.sizeHint().height() // 2)  # half the height of a button between them

        label = form._new_label(SimpleNamespace(label='Pacchetti', tooltip=None, capitalize_label=False))  # as the others
        form.layout().addRow(label, buttons)

    def _add_autostart_row(self) -> Optional[QCheckBox]:
        page = self._tab_page('core.tray')
        form = page.findChild(FormQt) if page else None

        if not form or not isinstance(form.layout(), QFormLayout):
            return

        check = QCheckBox()
        check.setCursor(Qt.CursorShape.PointingHandCursor)
        check.setToolTip("L'icona nella tray, che cerca gli aggiornamenti anche con StratoTanker chiuso: compare al "
                         "salvataggio e poi a ogni accesso")
        check.setChecked(tray.is_autostart())
        check.setMinimumHeight(QLineEdit().sizeHint().height() + 12)  # on the same line as its label, as the others
        label = form._new_label(SimpleNamespace(label='Avvia con la sessione', tooltip=None, capitalize_label=False))
        form.layout().insertRow(0, label, check)
        return check

    def _save_tray(self):
        """ the tray icon: its start with the session (and now, if just enabled) and its new settings """
        wanted = self.check_autostart.isChecked() if self.check_autostart else tray.is_autostart()

        if wanted != tray.is_autostart():
            try:
                tray.set_autostart(wanted)
            except OSError as e:
                dialog.show_message(title='Avvia con la sessione', body=f'{tray.AUTOSTART_FILE}: {e.strerror or e}',
                                    type_=MessageType.WARNING)
                return

            if wanted and not send(TRAY, 'reload'):
                tray.start_module('bauh.view.kirigami.tray')
                return

        send(TRAY, 'reload')

    def _run(self, method: str):
        """ the action runs in the main window (its questions, output and progress are there) """
        self.close()
        self.backend.run_method(method)

    def install_github(self, repo: str, kind: str):
        self.close()
        self.backend.install_github(repo, kind)

    def uninstall_package(self, kind: str, package: str):
        self.close()

        if not self.backend.uninstall_package(kind, package):
            dialog.show_message(title='Elimina repo GIT', body=f'{package}: non risulta installato.',
                                type_=MessageType.WARNING)

    def _new_info_tab(self) -> QWidget:
        page = QWidget()
        page.setLayout(QVBoxLayout())
        page.layout().setAlignment(Qt.AlignmentFlag.AlignCenter)
        page.layout().setSpacing(10)

        icon = QLabel()
        icon.setPixmap(QIcon.fromTheme('stratotanker', QIcon(ICON_FILE)).pixmap(96, 96))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        page.layout().addWidget(icon)

        for html, size in (('<b>StratoTanker</b>', 20), (f'Versione {__version__}', 0), (DESCRIPTION, 0),
                           (f'Costruito su <a href="{BAUH_URL}">bauh</a> di Vinícius Moreira (licenza zlib)', 0)):
            label = QLabel(html)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setWordWrap(True)
            label.setOpenExternalLinks(True)

            if size:
                font = label.font()
                font.setPointSize(size)
                label.setFont(font)

            page.layout().addWidget(label)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(page)
        return scroll

    def showEvent(self, event):
        """ at least as wide as the whole tab bar (no tab hidden behind the scroll arrows) """
        super(StratoSettingsWindow, self).showEvent(event)
        margins = self.layout().contentsMargins()
        tabs = self.tab_group.tabBar().sizeHint().width()
        frame = self.tab_group.style().pixelMetric(self.tab_group.style().PixelMetric.PM_DefaultFrameWidth) * 2
        width = tabs + frame + margins.left() + margins.right() + 24  # room for the tab bar's own spacing

        if self.minimumWidth() < width:
            self.setMinimumWidth(width)

        if self.width() < width:
            self.resize(width, self.height())

    def closeEvent(self, event):
        """ only this window: StratoTanker keeps running """
        self.deleteLater()

    def _apply_theme(self):
        """ the native style only: bauh's themes are not applied """

    def _save_settings(self):
        success, warnings = self.manager.save_settings(self.settings_model)

        if success:
            self._save_tray()
            ConfirmationDialog(title=self.i18n['success'].capitalize(),
                               body=f"<p>{self.i18n['settings.changed.success.warning']}</p>",
                               i18n=self.i18n, confirmation_label=self.i18n['ok'], confirmation_icon=False,
                               deny_button=False).ask()
            self.close()
        else:
            body = f"<p>{self.i18n['settings.error']}</p>" + ''.join(f'<p><b>* {w}</b></p>' for w in warnings or ())
            dialog.show_message(title=self.i18n['warning'].capitalize(), body=body, type_=MessageType.WARNING)


class GithubReposBox(QGroupBox):
    """ the GitHub repositories of a kind ('appimage' | 'flatpak'): add one (Enter), enable / disable the updates of
    each one (its check box), remove one (with or without its package) """

    def __init__(self, kind: str, window: StratoSettingsWindow):
        super(GithubReposBox, self).__init__('Repo GIT')
        self.kind, self.window = kind, window
        self.setLayout(QFormLayout())

        self.input = QLineEdit()
        self.input.setPlaceholderText('proprietario/repo o indirizzo GitHub, poi Invio')
        self.input.returnPressed.connect(self._add)
        self.layout().addRow(QLabel('Aggiungi repo GIT'), self.input)

        self.list = QListWidget()
        self.list.setToolTip('Spuntato: cerca le nuove release e le propone tra gli aggiornamenti')
        self.list.setMinimumHeight(110)
        self.list.itemChanged.connect(self._toggled)
        self.layout().addRow(self.list)

        self.bt_remove = QPushButton(QIcon.fromTheme('edit-delete'), 'Elimina repo GIT')
        self.bt_remove.setCursor(Qt.CursorShape.PointingHandCursor)
        self.bt_remove.clicked.connect(self._remove)
        self.layout().addRow(self.bt_remove)
        self.reload()

    @staticmethod
    def describe(entry: dict) -> str:
        if entry.get('package'):
            return f"{entry['repo']}  ·  {entry['package']} {entry.get('tag') or ''}".strip()

        return f"{entry['repo']}  ·  non installato"

    def reload(self):
        self.list.blockSignals(True)
        self.list.clear()
        entries = github_repos.of_kind(self.kind)

        for entry in entries:
            item = QListWidgetItem(self.describe(entry))
            item.setData(Qt.ItemDataRole.UserRole, entry['repo'])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if entry.get('enabled', True) else Qt.CheckState.Unchecked)
            self.list.addItem(item)

        if not entries:
            item = QListWidgetItem('Nessun repo aggiunto')
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)

        self.bt_remove.setEnabled(bool(entries))
        self.list.blockSignals(False)

    def _toggled(self, item: QListWidgetItem):
        repo = item.data(Qt.ItemDataRole.UserRole)

        if repo:
            github_repos.set_enabled(repo, self.kind, item.checkState() == Qt.CheckState.Checked)

    def _add(self):
        repo = github_repos.parse(self.input.text())

        if not repo:
            QMessageBox.warning(self, 'Aggiungi repo GIT', 'Scrivi il repo come proprietario/repo o come indirizzo '
                                                           'GitHub (es. https://github.com/proprietario/repo).')
            return

        if not github_repos.add(repo, self.kind):
            QMessageBox.information(self, 'Aggiungi repo GIT', f'{repo} è già nella lista.')
            return

        self.input.clear()
        self.reload()

        if QMessageBox.question(self, 'Aggiungi repo GIT', f'Installare ora il pacchetto di <b>{repo}</b>?') \
                == QMessageBox.StandardButton.Yes:
            self.window.install_github(repo, self.kind)

    def _remove(self):
        entries = github_repos.of_kind(self.kind)

        if not entries:
            return

        popup = QDialog(self)
        popup.setWindowTitle('Elimina repo GIT')
        popup.setLayout(QVBoxLayout())
        popup.layout().addWidget(QLabel('Scegli il repo da eliminare:'))

        choices = QListWidget()
        choices.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

        for entry in entries:
            choices.addItem(self.describe(entry))

        choices.setCurrentRow(0)
        popup.layout().addWidget(choices)

        buttons = QHBoxLayout()
        bt_with = QPushButton(QIcon.fromTheme('edit-delete'), 'Elimina anche il pacchetto installato')
        bt_without = QPushButton('Non eliminare il pacchetto installato')
        buttons.addWidget(bt_with)
        buttons.addWidget(bt_without)
        popup.layout().addLayout(buttons)

        def selected() -> Optional[dict]:
            row = choices.currentRow()
            return entries[row] if 0 <= row < len(entries) else None

        def update_buttons():
            entry = selected()
            bt_with.setEnabled(bool(entry and entry.get('package')))
            bt_without.setEnabled(bool(entry))

        def remove(with_package: bool):
            entry = selected()

            if not entry:
                return

            github_repos.remove(entry['repo'], self.kind)
            popup.accept()
            self.reload()

            if with_package and entry.get('package'):
                self.window.uninstall_package(self.kind, entry['package'])

        choices.currentRowChanged.connect(lambda _: update_buttons())
        bt_with.clicked.connect(lambda: remove(True))
        bt_without.clicked.connect(lambda: remove(False))
        update_buttons()
        popup.exec()
