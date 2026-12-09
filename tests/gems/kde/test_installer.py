import json
import os
import tarfile
import tempfile
import zipfile
from unittest import TestCase
from unittest.mock import patch

from bauh.gems.kde import installer, store


def _zip(path, files):
    with zipfile.ZipFile(path, 'w') as zf:
        for name, content in files.items():
            zf.writestr(name, content)


class PackageIdTest(TestCase):

    def test_metadata_json(self):
        with tempfile.TemporaryDirectory() as d:
            _zip(f'{d}/w.zip', {'kdoit/metadata.json': json.dumps({'KPlugin': {'Id': 'com.github.x.kdoit'}}),
                                'kdoit/contents/ui/main.qml': ''})
            self.assertEqual('com.github.x.kdoit', installer.package_id(f'{d}/w.zip'))

    def test_metadata_desktop_in_tar(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(f'{d}/src/old')
            with open(f'{d}/src/old/metadata.desktop', 'w') as f:
                f.write('[Desktop Entry]\nX-KDE-PluginInfo-Name=org.old.applet\n')
            with tarfile.open(f'{d}/w.tar.gz', 'w:gz') as tf:
                tf.add(f'{d}/src/old', arcname='old')
            self.assertEqual('org.old.applet', installer.package_id(f'{d}/w.tar.gz'))

    def test_plugin_id_from_files(self):
        with patch.object(installer, 'DATA_DIR', '/home/u/.local/share'):
            self.assertEqual('com.x.kdoit', installer.plugin_id_from_files(
                'plasmoids', ['/home/u/.local/share/plasma/plasmoids/com.x.kdoit/metadata.json']))


class ArchiveTest(TestCase):

    def test_extract_zip__folders_as_knewstuff_entries(self):
        with tempfile.TemporaryDirectory() as d:
            _zip(f'{d}/i.zip', {'MyIcons/index.theme': '[Icon Theme]', 'MyIcons/apps/a.svg': '<svg/>'})
            entries = installer.extract(f'{d}/i.zip', f'{d}/icons')
            self.assertEqual([f'{d}/icons/MyIcons/*'], entries)
            self.assertTrue(os.path.isfile(f'{d}/icons/MyIcons/apps/a.svg'))

    def test_extract_skips_paths_outside(self):
        with tempfile.TemporaryDirectory() as d:
            _zip(f'{d}/evil.zip', {'../../escape.txt': 'x', 'ok.colors': '[General]'})
            installer.extract(f'{d}/evil.zip', f'{d}/dest')
            self.assertFalse(os.path.exists(f'{d}/escape.txt'))
            self.assertTrue(os.path.isfile(f'{d}/dest/ok.colors'))

    def test_extract_plain_file(self):
        with tempfile.TemporaryDirectory() as d:
            with open(f'{d}/Nord.colors', 'w') as f:
                f.write('[General]')
            self.assertEqual([f'{d}/cs/Nord.colors'], installer.extract(f'{d}/Nord.colors', f'{d}/cs'))

    def test_remove_files__only_inside_home(self):
        with tempfile.TemporaryDirectory(dir=os.path.expanduser('~')) as d:
            os.makedirs(f'{d}/MyIcons/apps')
            open(f'{d}/x.colors', 'w').close()
            self.assertEqual(['/etc/passwd'], installer.remove_files([f'{d}/MyIcons/*', f'{d}/x.colors', '/etc/passwd']))
            self.assertFalse(os.path.exists(f'{d}/MyIcons'))
            self.assertFalse(os.path.exists(f'{d}/x.colors'))


class RegistryTest(TestCase):

    def test_add_and_remove(self):
        with tempfile.TemporaryDirectory() as d, patch.object(store, 'REGISTRY_DIR', d):
            content = {'id': 2364121, 'name': 'KDoit', 'typeid': 706, 'personid': 'me', 'version': '1.2.0',
                       'detailpage': 'https://store.kde.org/p/2364121'}
            installer.registry_add('plasmoids', content, [f'{d}/kdoit/metadata.json'])
            installer.registry_add('plasmoids', dict(content, version='1.3.0'), [f'{d}/kdoit/metadata.json'])

            entries = store.read_registry(('plasmoids',), include_stale=True)
            self.assertEqual(1, len(entries))  # replaced, not duplicated
            self.assertEqual('1.3.0', entries[0]['version'])
            self.assertEqual('installed', entries[0]['status'])

            installer.registry_remove('plasmoids', '2364121')
            self.assertEqual([], store.read_registry(('plasmoids',), include_stale=True))


class DownloadsTest(TestCase):

    def test_get_downloads(self):
        content = {'downloadlink1': 'https://f/1.zip', 'downloadname1': 'w-1.zip', 'downloadsize1': 44,
                   'download_version1': '1.2.0', 'downloadlink2': 'https://f/2.tar.xz', 'downloadname2': 'w-2.tar.xz'}
        files = store.get_downloads(content)
        self.assertEqual(['w-1.zip', 'w-2.tar.xz'], [f['name'] for f in files])
        self.assertEqual('1.2.0', files[0]['version'])
