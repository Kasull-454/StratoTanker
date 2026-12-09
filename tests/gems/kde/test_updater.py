from unittest import TestCase
from unittest.mock import Mock, patch

from bauh.gems.kde import updater
from bauh.gems.kde.controller import clean_summary

CHECK_OUTPUT = """2 updates available.
 NAME                      CURRENT  AVAILABLE  ID       SIZE      TYPE          
 KDoit                       1.0.1      1.2.0  2364121  44.0 KiB  Plasma Widget 
 Slot-Gradient-Dark-Icons      N/A        N/A  2278954  21.5 MiB  Icon Theme    
"""


class ParseTableTest(TestCase):

    def test_parse_table__must_read_rows_and_unknown_versions(self):
        rows = updater.parse_table(CHECK_OUTPUT, updater.CHECK_COLUMNS)
        self.assertEqual(2, len(rows))
        self.assertEqual({'name': 'KDoit', 'current': '1.0.1', 'available': '1.2.0', 'id': '2364121',
                          'size': '44.0 KiB', 'type': 'Plasma Widget'}, rows[0])
        self.assertIsNone(rows[1]['current'])
        self.assertIsNone(rows[1]['available'])

    def test_parse_table__must_ignore_ansi_colors(self):
        rows = updater.parse_table('\x1b[1m NAME  CURRENT\x1b[0m\n \x1b[32mFoo Bar\x1b[0m  1.0\n', ('name', 'current'))
        self.assertEqual([{'name': 'Foo Bar', 'current': '1.0'}], rows)


class CleanSummaryTest(TestCase):

    def test_clean_summary__must_strip_html_and_entities(self):
        self.assertEqual('Features - Drag & drop', clean_summary('<h2>Features<br />- Drag &amp; drop</h2>'))


class UpgradeNameTest(TestCase):
    """ 'plasmoid-updater update' needs its own component name, not the KDE Store one """

    REGISTRY = [{'id': '2364121', 'name': 'KDoit - To Do Widget', 'knsrc': 'plasmoids', 'version': '1.0.1'}]

    def setUp(self):
        from bauh.gems.kde.controller import KdeStoreManager
        context = Mock()
        context.i18n = Mock(__getitem__=lambda _, k: k, get=lambda k, d=None: k)
        self.manager = KdeStoreManager(context)

    @patch('bauh.gems.kde.updater.get_path', return_value='/bin/plasmoid-updater')
    @patch('bauh.gems.kde.updater.check', return_value=updater.parse_table(CHECK_OUTPUT, updater.CHECK_COLUMNS))
    @patch('bauh.gems.kde.store.read_registry', return_value=REGISTRY)
    def test_upgrade__uses_the_updater_name(self, *_):
        pkg = next(p for p in self.manager.read_installed(None, internet_available=True).installed if p.id == '2364121')
        self.assertEqual('KDoit', pkg.updater_name)

        requirements = Mock(to_upgrade=[Mock(pkg=pkg)])

        with patch('bauh.gems.kde.updater.update') as update, \
                patch('bauh.gems.kde.controller.ProcessHandler') as handler:
            handler.return_value.handle_simple.return_value = (True, '')
            self.assertTrue(self.manager.upgrade(requirements, None, Mock()))

        update.assert_called_once_with('KDoit')

    @patch('bauh.gems.kde.updater.get_path', return_value='/bin/plasmoid-updater')
    @patch('bauh.gems.kde.updater.check', return_value=updater.parse_table(CHECK_OUTPUT, updater.CHECK_COLUMNS))
    def test_updater_name__looked_up_by_id(self, *_):
        from bauh.gems.kde.model import KdeStoreItem
        pkg = KdeStoreItem(id='2364121', name='KDoit - To Do Widget', knsrc='plasmoids')
        self.assertEqual('KDoit', self.manager._updater_name(pkg))


class StaleRegistryTest(TestCase):
    """ items removed without KNewStuff (e.g. from the system settings) leave their registry entry behind """

    def test_is_present(self):
        import tempfile
        from bauh.gems.kde import store

        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(store.is_present({'installedfiles': [f'{d}/*']}))  # the folder exists
            self.assertFalse(store.is_present({'installedfiles': [f'{d}/gone/*', f'{d}/gone.svg']}))
            self.assertTrue(store.is_present({'installedfiles': []}))  # nothing recorded: trusted

    @patch('bauh.gems.kde.updater.get_path', return_value='/bin/plasmoid-updater')
    @patch('bauh.gems.kde.updater.check', return_value=updater.parse_table(CHECK_OUTPUT, updater.CHECK_COLUMNS))
    @patch('bauh.gems.kde.store.stale_ids', return_value={'2278954'})
    def test_check_updates__skips_removed_items(self, *_):
        from bauh.gems.kde.controller import KdeStoreManager
        manager = KdeStoreManager(Mock())
        self.assertEqual(['KDoit'], [r['name'] for r in manager._check_updates()])
