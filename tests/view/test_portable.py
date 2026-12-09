import json
import os
import tempfile
from unittest import TestCase
from unittest.mock import Mock

from bauh.view.core.portable import gen_export, read_export, PortableActions, \
    path_from_arg, repo_name, read_flatpak_file


class PortableTest(TestCase):

    def test_export_round_trip(self):
        data = gen_export([{'id': 'org.kde.kate', 'origin': 'flathub', 'installation': 'user'}],
                          [{'name': 'LocalSend', 'url': 'https://x/LocalSend.AppImage'}])
        read = read_export(json.dumps(data))
        self.assertEqual('org.kde.kate', read['flatpak'][0]['id'])
        self.assertEqual('LocalSend', read['appimage'][0]['name'])

    def test_read_export__other_files(self):
        self.assertIsNone(read_export('{"flatpak": []}'))
        self.assertIsNone(read_export('not json'))
        self.assertEqual([], read_export(json.dumps(gen_export([{'name': 'no id'}], [])))['flatpak'])


class FakeOstreeManager:
    __module__ = 'bauh.gems.ostree.controller'

    def __init__(self):
        self.installed = []

    def is_enabled(self):
        return True

    def install_rpm_file(self, file_path, watcher):
        self.installed.append(file_path)
        return True


class InstallLocalRpmTest(TestCase):

    def test_install_file__rpm_layered_with_rpm_ostree(self):
        ostree = FakeOstreeManager()
        generic = Mock(managers=[ostree], _can_work=lambda m: True)
        actions = PortableActions(generic)

        self.assertTrue(actions.is_available())
        self.assertTrue(actions._install_file('/home/u/Downloads/pkg-1.0.x86_64.RPM', None, Mock()))
        self.assertEqual(['/home/u/Downloads/pkg-1.0.x86_64.RPM'], ostree.installed)


class OpenedFileTest(TestCase):

    def test_path_from_arg(self):
        self.assertEqual('/home/u/Scaricati/My App.flatpakref',
                         path_from_arg('file:///home/u/Scaricati/My%20App.flatpakref'))
        self.assertEqual('/tmp/x.AppImage', path_from_arg('/tmp/x.AppImage'))
        self.assertIsNone(path_from_arg(None))

    def test_repo_name(self):
        self.assertEqual('flathub-beta', repo_name('/tmp/flathub-beta.flatpakrepo', {}))
        self.assertEqual('gnome-nightly', repo_name('/tmp/GNOME Nightly.flatpakrepo', {}))

    def test_read_flatpak_file(self):
        with tempfile.NamedTemporaryFile('w', suffix='.flatpakref', delete=False) as f:
            f.write('[Flatpak Ref]\nName=org.example.App\nTitle=Example\nUrl=https://dl.example.org/repo/\n')

        try:
            self.assertEqual({'Name': 'org.example.App', 'Title': 'Example', 'Url': 'https://dl.example.org/repo/'},
                             read_flatpak_file(f.name, 'Flatpak Ref'))
            self.assertEqual({}, read_flatpak_file(f.name, 'Flatpak Repo'))
        finally:
            os.remove(f.name)

    def test_install_opened_file__denied(self):
        with tempfile.NamedTemporaryFile('w', suffix='.flatpakrepo', delete=False) as f:
            f.write('[Flatpak Repo]\nTitle=Example\nUrl=https://dl.example.org/repo/\n')

        try:
            i18n = {'portable.repo': 'Repo', 'portable.repo.body': '{name} ({url})', 'proceed': 'ok', 'cancel': 'no'}
            actions = PortableActions(Mock(managers=[], i18n=i18n))
            actions._install_file = Mock()
            watcher = Mock()
            watcher.request_confirmation.return_value = False
            actions.open_file_action(f.name)

            self.assertFalse(actions.install_opened_file(None, watcher))
            actions._install_file.assert_not_called()
            self.assertIn('https://dl.example.org/repo/', watcher.request_confirmation.call_args.kwargs['body'])
            self.assertIsNone(actions.opened_file)
        finally:
            os.remove(f.name)
