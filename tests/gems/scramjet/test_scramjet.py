import os
import tempfile
from unittest import TestCase
from unittest.mock import Mock, patch

from bauh.gems.scramjet import scramjet
from bauh.gems.scramjet.controller import ScramjetManager

META = """mode=user
kind=cmake
installed=2026-11-17T17:20:41+01:00
commit=5168515
recipe=/recipes/breeze-ng.scram
abi:qt6-qtbase=6.11.2-3.fc45
abi:kf6-kconfig=6.31.0-1.fc45
"""


class ScramjetTest(TestCase):

    def test_parse_meta(self):
        meta = scramjet.parse_meta(META)
        self.assertEqual('user', meta['mode'])
        self.assertEqual('5168515', meta['commit'])
        self.assertEqual({'qt6-qtbase': '6.11.2-3.fc45', 'kf6-kconfig': '6.31.0-1.fc45'}, meta['abi'])

    def test_abi_key(self):
        self.assertEqual('6.11', scramjet.abi_key('6.11.2-3.fc45', 'minor'))
        self.assertEqual('6.11.2', scramjet.abi_key('6.11.2-3.fc45', 'version'))
        self.assertEqual('6.11.2-3.fc45', scramjet.abi_key('6.11.2-3.fc45', 'release'))

    def test_abi_changes__by_level(self):
        meta = scramjet.parse_meta(META)
        host = {'qt6-qtbase': '6.11.3-1.fc45', 'kf6-kconfig': '6.32.0-1.fc45'}
        self.assertEqual([('kf6-kconfig', '6.31.0-1.fc45', '6.32.0-1.fc45')], scramjet.abi_changes(meta, host, 'minor'))
        self.assertEqual(2, len(scramjet.abi_changes(meta, host, 'version')))

    def test_parse_search__ignores_colors(self):
        out = 'better-blur-dx   Effetto blur avanzato\n\x1b[2mglance\x1b[0m           Glance: striscia\n'
        self.assertEqual([('better-blur-dx', 'Effetto blur avanzato'), ('glance', 'Glance: striscia')],
                         scramjet.parse_search(out))

    def test_parse_info(self):
        out = 'Nome:        glance\nDescrizione: Glance: striscia\nTipo:        cmake\nAltro: x\n'
        self.assertEqual({'name': 'glance', 'description': 'Glance: striscia', 'kind': 'cmake'},
                         scramjet.parse_info(out))

    def test_read_recipe_vars__without_running_it(self):
        with tempfile.NamedTemporaryFile('w', suffix='.scram', delete=False) as f:
            f.write('pkgname=x\npkgdesc="Un effetto per KWin"  # commento\nkind=script\nrm -rf /tmp/nope\n')

        try:
            self.assertEqual({'pkgdesc': 'Un effetto per KWin', 'kind': 'script'}, scramjet.read_recipe_vars(f.name))
        finally:
            os.remove(f.name)

    def test_read_recipe_vars__sjpkg(self):
        with tempfile.NamedTemporaryFile('w', suffix='.sjpkg', delete=False) as f:
            f.write('sjpkg: 1\nname: glance\ndescription: "Glance: striscia"\nurl: https://x.org\n'
                    'source:\n  git: https://git.x.org/glance\nabi: [qt6-qtbase]\n')

        try:
            self.assertEqual({'pkgdesc': 'Glance: striscia', 'url': 'https://x.org', 'source_git': 'https://git.x.org/glance',
                              'kind': 'build'}, scramjet.read_recipe_vars(f.name))
        finally:
            os.remove(f.name)

    def test_recipe_base(self):
        self.assertEqual('better-blur-dx', scramjet.recipe_base('/r/better-blur-dx.scram'))
        self.assertEqual('glance', scramjet.recipe_base('/r/glance.sjpkg'))

    def test_parse_info__go_version(self):
        out = ('Nome:        breeze-ng\nPacchetto:   /r/breeze-ng.sjpkg\nTipo:        build\n'
               'Varianti:    default, x11\nbuild:       cmake\n')
        info = scramjet.parse_info(out)
        self.assertEqual({'name': 'breeze-ng', 'recipe': '/r/breeze-ng.sjpkg', 'kind': 'build',
                          'variants': 'default, x11'}, info)
        self.assertEqual(['default', 'x11'], scramjet.parse_variants(info['variants']))

    def test_read_config(self):
        with tempfile.NamedTemporaryFile('w', delete=False) as f:
            f.write('# config\nBOX_NAME="my-distrobox"\nABI_LEVEL=version\n')

        try:
            self.assertEqual({'BOX_NAME': 'my-distrobox', 'ABI_LEVEL': 'version'}, scramjet.read_config(f.name))
        finally:
            os.remove(f.name)

    @patch(f'{scramjet.__name__}.SimpleProcess')  # it would start the process
    @patch(f'{scramjet.__name__}.get_path', return_value='/bin/scramjet')
    def test_install__detached_without_colors(self, _, process):
        scramjet.install('glance', system=True)
        cmd = process.call_args.args[0]
        self.assertEqual(['setsid', '-w', 'bash', '-c'], cmd[:4])
        self.assertIn('pipefail', cmd[4])
        self.assertEqual(['/bin/scramjet', 'install', '--system', 'glance'], cmd[5:])

        scramjet.install('breeze-ng', variant='x11')
        self.assertEqual(['/bin/scramjet', 'install', '--variant', 'x11', 'breeze-ng'], process.call_args.args[0][5:])


class ScramjetManagerTest(TestCase):

    def setUp(self):
        context = Mock()
        context.i18n = Mock(__getitem__=lambda _, k: k)
        self.manager = ScramjetManager(context)

    @patch(f'{scramjet.__name__}.upstream_commits', return_value=0)
    @patch(f'{scramjet.__name__}.host_versions', return_value={'qt6-qtbase': '6.12.0-1.fc45', 'kf6-kconfig': '6.31.0-1.fc45'})
    @patch(f'{scramjet.__name__}.read_config', return_value={})
    @patch(f'{scramjet.__name__}.read_installed', return_value={'breeze-ng': scramjet.parse_meta(META)})
    def test_read_installed__abi_change_means_update(self, *_):
        pkg = self.manager.read_installed(None, internet_available=True).installed[0]
        self.assertTrue(pkg.update)
        self.assertEqual(1, len(pkg.update_reasons))

    @patch(f'{scramjet.__name__}.upstream_commits', return_value=0)
    @patch(f'{scramjet.__name__}.host_versions', return_value={})
    @patch(f'{scramjet.__name__}.read_config', return_value={})
    @patch(f'{scramjet.__name__}.read_installed', return_value={'kwin-effects-better-blur-dx': scramjet.parse_meta(
        'mode=user\nrecipe=/recipes/better-blur-dx.scram\n')})
    @patch(f'{scramjet.__name__}.search', return_value=[('better-blur-dx', 'blur'), ('glance', 'Glance')])
    def test_search__matches_installed_by_recipe_name(self, *_):
        res = self.manager.search('', None)
        self.assertEqual(['kwin-effects-better-blur-dx'], [p.name for p in res.installed])
        self.assertEqual(['glance'], [p.name for p in res.new])

    @patch(f'{scramjet.__name__}.info', return_value={'kind': 'prebuilt'})
    def test_ask_options__self_installed_without_variants_asks_nothing(self, _):
        watcher = Mock()
        self.assertEqual((False, None), self.manager._ask_options(Mock(name='x'), watcher))
        watcher.request_confirmation.assert_not_called()

    @patch(f'{scramjet.__name__}.info', return_value={'kind': 'build', 'variants': 'default, x11'})
    def test_ask_options__mode_and_variant(self, _):
        watcher = Mock()

        def choose(**kwargs):
            mode, variant = kwargs['components']
            mode.value = next(o for o in mode.options if o.value == 'system')
            variant.value = next(o for o in variant.options if o.value == 'x11')
            return True

        watcher.request_confirmation.side_effect = choose
        self.assertEqual((True, 'x11'), self.manager._ask_options(Mock(name='x'), watcher))
