from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from bauh.gems.flatpak.model import FlatpakApplication
from bauh.view.kirigami.backend import Backend


def view(installation=None, id_='com.nextcloud.desktopclient.nextcloud', installed=True):
    model = FlatpakApplication(id=id_, name='Nextcloud', installation=installation, installed=installed, i18n=Mock())
    return SimpleNamespace(model=model)


class InstalledViewTest(TestCase):

    def installed_view(self, row, *installed):
        backend = SimpleNamespace(_installed=SimpleNamespace(pkgs=list(installed)))
        return Backend.installed_view(backend, row)

    def test_a_catalog_row_uninstalls_the_installed_package(self):
        catalog_row, user = view(), view('user')  # the catalog row: no installation, so 'system' for bauh's model
        self.assertEqual('system', catalog_row.model.installation)
        self.assertIs(user, self.installed_view(catalog_row, view('user', 'other.app'), user))

    def test_the_same_installation_first(self):
        user, system = view('user'), view('system')
        self.assertIs(system, self.installed_view(view('system'), user, system))

    def test_an_installed_row_or_an_unknown_package_stays(self):
        user = view('user')
        self.assertIs(user, self.installed_view(user, user))
        other = view(id_='not.installed')
        self.assertIs(other, self.installed_view(other, user))
        self.assertIsNone(self.installed_view(None, user))
