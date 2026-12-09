import os
from unittest import TestCase
from unittest.mock import Mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PyQt6.QtWidgets import QApplication

from bauh.view.kirigami.models import PackageModel, icon_source
from bauh.view.qt.view_model import PackageView

app = QApplication.instance() or QApplication([])


def package(**kwargs) -> Mock:
    pkg = Mock(name='pkg', installed=True, update=False, icon_url=None, id='x', version='1.0', latest_version='1.0',
               gem_name='flatpak', status=None)
    pkg.name = kwargs.pop('name', 'X')
    pkg.supports_disk_cache.return_value = False
    pkg.get_default_icon_path.return_value = '/nonexistent/default.svg'
    pkg.configure_mock(**kwargs)
    return pkg


class PackageModelTest(TestCase):

    def setUp(self):
        self.model = PackageModel(i18n={})

    def test_icon_source(self):
        self.assertEqual('', icon_source(None))
        self.assertEqual('', icon_source('/nonexistent/icon.png'))
        self.assertEqual('kamoso', icon_source('kamoso'))
        self.assertTrue(icon_source(__file__).startswith('file:///'))

    def test_new_version__empty_when_unknown(self):
        """ Flatpak only knows that there is an update: no 'undefined' on the page """
        view = Mock(model=package(update=True, latest_version=None))
        self.assertEqual('', self.model.value(view, 'newVersion'))

        view = Mock(model=package(update=True, latest_version='2.0'))
        self.assertEqual('2.0', self.model.value(view, 'newVersion'))

    def test_app_icon__url_kept_for_download(self):
        pkg = package(icon_url='https://example.org/icon.png', id='no.such.icon.in.theme')
        self.assertEqual('https://example.org/icon.png', PackageModel.app_icon(pkg))

    def test_selected(self):
        views = [Mock(update_checked=True), Mock(update_checked=False)]
        self.model.set_packages(views)
        self.assertEqual(1, self.model.selectedCount)
        self.model.setSelected(1, True)
        self.assertEqual(2, self.model.selectedCount)
