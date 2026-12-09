import json
from unittest import TestCase
from unittest.mock import Mock, patch

from bauh.gems.cargo import cargo
from bauh.gems.cargo.controller import CargoManager

CRATES2 = json.dumps({'installs': {
    'blue-build 0.9.37 (registry+https://github.com/rust-lang/crates.io-index)': {'bins': ['bluebuild']},
    'mytool 0.1.0 (git+https://github.com/me/mytool#abc123)': {'bins': ['mytool']},
    'broken key': {}
}})


class CargoTest(TestCase):

    def test_parse_install_key(self):
        self.assertEqual(('matugen', '4.2.0', 'registry', 'https://github.com/rust-lang/crates.io-index'),
                         cargo.parse_install_key('matugen 4.2.0 (registry+https://github.com/rust-lang/crates.io-index)'))
        self.assertIsNone(cargo.parse_install_key('nothing'))

    def test_parse_crates2(self):
        crates = cargo.parse_crates2(CRATES2)
        self.assertEqual(['blue-build', 'mytool'], [c['name'] for c in crates])
        self.assertTrue(cargo.is_registry(crates[0]))
        self.assertFalse(cargo.is_registry(crates[1]))
        self.assertEqual(['bluebuild'], crates[0]['bins'])

    def test_parse_crates2__invalid(self):
        self.assertEqual([], cargo.parse_crates2('{'))

    @patch(f'{cargo.__name__}.SimpleProcess')  # it would start the process
    @patch(f'{cargo.__name__}.get_path', return_value='/bin/cargo')
    def test_install__locked(self, _, process):
        cargo.install('ripgrep')
        self.assertEqual(['/bin/cargo', 'install', '--locked', 'ripgrep'], process.call_args.args[0])

    def test_is_newer(self):
        self.assertTrue(cargo.is_newer('0.9.42', '0.9.37'))
        self.assertTrue(cargo.is_newer('1.0.0', '1.0.0-beta.2'))
        self.assertFalse(cargo.is_newer('1.0.0-rc.1', '1.0.0'))
        self.assertFalse(cargo.is_newer('0.10.0', '0.10.0'))
        self.assertFalse(cargo.is_newer(None, '1.0.0'))


class CargoManagerTest(TestCase):

    def setUp(self):
        self.manager = CargoManager(Mock(i18n={}))

    @patch(f'{cargo.__name__}.read_installed', return_value=cargo.parse_crates2(CRATES2))
    @patch(f'{cargo.__name__}.get_crates', return_value={'blue-build': {'name': 'blue-build', 'max_stable_version': '0.9.42',
                                                                       'description': ' A  build\ntool '}})
    def test_read_installed__updates_only_for_registry_crates(self, *_):
        pkgs = {p.name: p for p in self.manager.read_installed(None, internet_available=True).installed}
        self.assertTrue(pkgs['blue-build'].update)
        self.assertEqual('0.9.42', pkgs['blue-build'].latest_version)
        self.assertEqual('A build tool', pkgs['blue-build'].description)
        self.assertFalse(pkgs['mytool'].update)
        self.assertEqual('git', pkgs['mytool'].source)

    @patch(f'{cargo.__name__}.read_installed', return_value=cargo.parse_crates2(CRATES2))
    @patch(f'{cargo.__name__}.search', return_value=[
        {'name': 'ripgrep', 'max_stable_version': '15.2.0', 'description': 'search'},
        {'name': 'serde', 'max_stable_version': '1.0.228', 'description': 'library'},
        {'name': 'blue-build', 'max_stable_version': '0.9.42', 'description': 'build'}])
    def test_search__hides_libraries_and_marks_installed(self, *_):
        bins = {'ripgrep': ['rg'], 'serde': []}

        with patch(f'{cargo.__name__}.get_bin_names', side_effect=lambda http, name, version: bins[name]) as get_bins:
            res = self.manager.search('x', None)

        self.assertEqual(['ripgrep'], [p.name for p in res.new])
        self.assertEqual(['rg'], res.new[0].bins)
        self.assertEqual(['blue-build'], [p.name for p in res.installed])
        self.assertTrue(res.installed[0].update)
        self.assertNotIn('blue-build', {c.args[1] for c in get_bins.call_args_list})  # installed: no request

    @patch(f'{cargo.__name__}.read_installed', return_value=[])
    @patch(f'{cargo.__name__}.search', return_value=[{'name': 'ripgrep', 'max_stable_version': '15.2.0'}])
    def test_search__bins_are_cached(self, *_):
        with patch(f'{cargo.__name__}.get_bin_names', return_value=['rg']) as get_bins:
            self.manager.search('rg', None)
            self.manager.search('rg', None)

        self.assertEqual(1, get_bins.call_count)
