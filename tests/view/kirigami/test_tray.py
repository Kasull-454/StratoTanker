import configparser
import os
import subprocess
import tempfile
import time
from unittest import TestCase
from unittest.mock import patch, Mock

from bauh.view.kirigami import tray

UPDATES = [{'id': 'a', 'name': 'A', 'version': '1', 'type': 'Flatpak'},
           {'id': 'b', 'name': 'B', 'version': None, 'type': 'Flatpak'},
           {'id': 'c', 'name': 'C', 'version': '+2', 'type': 'scramjet'}]


class TrayTest(TestCase):

    def test_parse_updates(self):
        self.assertEqual([], tray.parse_updates('[]\n'))
        self.assertEqual([{'id': 'a'}], tray.parse_updates('a warning\n[{"id": "a"}]\n'))
        self.assertIsNone(tray.parse_updates(''))
        self.assertIsNone(tray.parse_updates('Traceback\n{"id": 1}'))

    def test_describe(self):
        self.assertEqual('Tutto aggiornato', tray.describe([])['title'])
        self.assertEqual('1 aggiornamento disponibile', tray.describe(UPDATES[:1])['title'])
        self.assertEqual({'title': '3 aggiornamenti disponibili', 'body': 'Flatpak: 2 · ScramJet: 1'},
                         tray.describe(UPDATES))

    @patch('bauh.view.kirigami.tray.subprocess.Popen')
    @patch('bauh.view.kirigami.tray.InternetChecker')
    def test_list_updates__unknown_when_offline_or_failed(self, checker: Mock, popen: Mock):
        checker.return_value.is_available.return_value = False
        self.assertIsNone(tray.list_updates(Mock()))
        popen.assert_not_called()

        checker.return_value.is_available.return_value = True
        popen.return_value = Mock(returncode=1, **{'communicate.return_value': ('[]', 'error')})
        self.assertIsNone(tray.list_updates(Mock()))

        popen.return_value = Mock(returncode=0, **{'communicate.return_value': ('[]', 'a warning')})
        self.assertEqual([], tray.list_updates(Mock()))

    def test_stop_check__its_commands_too(self):
        process = subprocess.Popen(['sh', '-c', 'sleep 60 & echo $!; wait'], stdout=subprocess.PIPE, text=True,
                                   start_new_session=True)

        with process:
            child = int(process.stdout.readline())
            tray.stop_check(process)
            self.assertNotEqual(0, process.wait(5))

        for _ in range(50):
            try:
                with open(f'/proc/{child}/stat') as f:
                    if f.read().rsplit(')', 1)[1].split()[0] == 'Z':
                        return  # ended
            except OSError:
                return

            time.sleep(0.1)

        self.fail('the command is still running')

    def test_autostart(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(tray, 'AUTOSTART_DIR', f'{folder}/autostart'), \
                patch.object(tray, 'AUTOSTART_FILE', f'{folder}/autostart/tray.desktop'):
            tray.set_autostart(False)
            self.assertFalse(tray.is_autostart())
            tray.set_autostart(True)
            self.assertTrue(tray.is_autostart())

            parser = configparser.ConfigParser(interpolation=None)
            parser.read(tray.AUTOSTART_FILE)
            self.assertTrue(parser['Desktop Entry']['Exec'].endswith('-m bauh.view.kirigami.tray'))
            self.assertTrue(os.path.isdir(os.path.join(parser['Desktop Entry']['Path'], 'bauh')))

            tray.set_autostart(False)
            self.assertFalse(tray.is_autostart())
