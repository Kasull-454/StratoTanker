from unittest import TestCase
from unittest.mock import patch, Mock

from bauh import __app_name__
from bauh.gems.flatpak import flatpak, VERSION_1_2


class FlatpakTest(TestCase):

    @patch(f'{__app_name__}.gems.flatpak.flatpak.SimpleProcess')
    @patch(f'{__app_name__}.gems.flatpak.flatpak.ProcessHandler.handle_simple', return_value=(True, """
    Looking for updates...

    \tID\tArch\tBranch\tRemote\tDownload
    1.\t \torg.xpto.Xnote\tx86_64\tstable\tflathub\t< 4.3 MB

    """))
    def test_map_update_download_size__for_flatpak_1_2(self, SimpleProcess: Mock, handle_simple: Mock):
        download_size = flatpak.map_update_download_size(app_ids={'org.xpto.Xnote'}, installation='user', version=VERSION_1_2)
        SimpleProcess.assert_called_once()
        handle_simple.assert_called_once()

        self.assertEqual({'org.xpto.Xnote': 4300000}, download_size)


class ParseUpdateLineTest(TestCase):

    def test_without_arch_column(self):
        from bauh.gems.flatpak.flatpak import parse_update_line
        self.assertEqual(('full', 'org.gnome.Platform.Locale/50/system/flathub', None),
                         parse_update_line(' 4.\t   \torg.gnome.Platform.Locale\t50\tu\tflathub\t< 386,8 MB', 'system'))
        self.assertEqual(('partial', 'ch.protonmail.protonmail_bridge.Locale/stable/system/flathub', None),
                         parse_update_line(' 1.\t   \tch.protonmail.protonmail_bridge.Locale\tstable\tu\tflathub\t< 135,3 kB (partial)', 'system'))

    def test_with_arch_column(self):
        """ 'flatpak update' adds it when the installation has refs of more than one architecture """
        from bauh.gems.flatpak.flatpak import parse_update_line
        self.assertEqual(('full', 'com.bitwarden.desktop/stable/user/flathub', 'x86_64'),
                         parse_update_line(' 6.\t   \tcom.bitwarden.desktop\tx86_64\tstable\tu\tflathub\t< 206,8 MB', 'user'))
        self.assertEqual(('partial', 'org.gnome.Platform.Locale/50/user/flathub', 'aarch64'),
                         parse_update_line('15.\t   \torg.gnome.Platform.Locale\taarch64\t50\tu\tflathub\t< 386,8 MB (partial)', 'user'))

    def test_new_and_ignored_operations(self):
        from bauh.gems.flatpak.flatpak import parse_update_line
        self.assertEqual('new', parse_update_line(' 2.\t \torg.kde.Platform\t6.11\ti\tflathub\t< 300 MB', 'user')[0])
        self.assertIsNone(parse_update_line(' 3.\t \torg.old.Runtime\t1\tr\tflathub\t', 'user'))
        self.assertIsNone(parse_update_line('Looking for updates…', 'user'))
