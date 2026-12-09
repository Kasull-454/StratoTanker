from unittest import TestCase
from unittest.mock import Mock, patch

from bauh.gems.flatpak import flatpak
from bauh.gems.flatpak.controller import FlatpakManager
from bauh.gems.flatpak.model import FlatpakApplication

REMOTES = """fedora\t-\tsystem,oci
flathub\tFlathub\tsystem
FlatPark\tFlatPark\tuser
flathub\tFlathub\tuser
debug-origin\tLocal repo\tuser,no-enumerate,no-gpg-verify
"""

REMOTE_INFO = """
calibre - The one stop solution to all your e-book needs

          ID: com.calibre_ebook.calibre
         Ref: app/com.calibre_ebook.calibre/x86_64/stable
        Arch: x86_64
      Branch: stable
     Version: 9.18.0
     License: GPL-3.0-only
  Collection: org.flathub.Stable
Download Size: 352.7 MB
"""


def _src(remote, installation, version):
    return {'remote': remote, 'title': None, 'installation': installation, 'version': version,
            'ref': 'app/x/x86_64/stable', 'download_size': '1 MB'}


class RemotesTest(TestCase):

    @patch(f'{flatpak.__name__}.run_cmd', return_value=REMOTES)
    def test_list_remotes_info(self, _):
        remotes = flatpak.list_remotes_info()
        self.assertEqual(5, len(remotes))
        self.assertEqual({'name': 'fedora', 'title': None, 'installation': 'system', 'enumerable': True}, remotes[0])
        self.assertFalse(remotes[4]['enumerable'])

    def test_parse_remote_info(self):
        info = flatpak.parse_remote_info(REMOTE_INFO)
        self.assertEqual('app/com.calibre_ebook.calibre/x86_64/stable', info['Ref'])
        self.assertEqual('9.18.0', info['Version'])
        self.assertEqual('352.7 MB', info['Download Size'])

    def test_parse_remote_info__error(self):
        self.assertIsNone(flatpak.parse_remote_info("error: Can't find ref x"))

    def test_find_sources__skips_not_enumerable_and_missing(self):
        infos = {('fedora', 'system'): {'Ref': 'r', 'Version': '9.15.0'},
                 ('flathub', 'user'): {'Ref': 'r', 'Version': '9.18.0', 'Download Size': '1 MB'}}

        with patch(f'{flatpak.__name__}.run_cmd', return_value=REMOTES), \
                patch(f'{flatpak.__name__}.get_remote_app_info', side_effect=lambda r, a, i: infos.get((r, i))) as info:
            sources = flatpak.find_sources('x', ('user', 'system'))

        self.assertEqual({('fedora', 'system'), ('flathub', 'user')},
                         {(s['remote'], s['installation']) for s in sources})
        self.assertNotIn('debug-origin', {c.args[0] for c in info.call_args_list})

    def test_version_key(self):
        self.assertGreater(flatpak.version_key('9.18.0'), flatpak.version_key('9.15.0'))
        self.assertGreater(flatpak.version_key('v2.10'), flatpak.version_key('2.9.92'))
        self.assertLess(flatpak.version_key(None), flatpak.version_key('0.1'))


class ChooseSourceTest(TestCase):

    def setUp(self):
        context = Mock(root_user=False)
        context.i18n = Mock(__getitem__=lambda _, k: k + ' {}')
        self.manager = FlatpakManager(context)
        self.manager._find_rpm_source = Mock(return_value=None)  # no real "dnf" calls
        self.manager.configman = Mock(get_config=Mock(return_value={'installation_level': None}))
        self.pkg = FlatpakApplication(id='x', name='X', origin='fedora,flathub')
        self.watcher = Mock()

    def _choose(self, sources, preferred, confirm=True, rpm=None):
        shown = {}

        def _confirm(**kwargs):
            shown['options'] = kwargs['components'][0].options
            shown['default'] = kwargs['components'][0].value
            return confirm

        self.watcher.request_confirmation.side_effect = _confirm

        def _find(app_id, levels):
            shown['levels'] = tuple(levels)
            return [src for src in sources if src['installation'] in levels]

        with patch(f'{flatpak.__name__}.find_sources', side_effect=_find), \
                patch.object(self.manager, '_find_rpm_source', return_value=rpm):
            res = self.manager._choose_source(self.pkg, self.watcher, preferred)

        return res, shown

    def test_single_source__no_dialog(self):
        (proceed, source), _ = self._choose([_src('flathub', 'user', '1')], 'user')
        self.assertTrue(proceed)
        self.assertEqual('flathub', source['remote'])
        self.watcher.request_confirmation.assert_not_called()

    def test_no_source(self):
        (proceed, source), _ = self._choose([], 'user')
        self.assertTrue(proceed)
        self.assertIsNone(source)

    def test_many_sources__preferred_level_and_newest_first(self):
        sources = [_src('fedora', 'system', '9.15.0'), _src('flathub', 'system', '9.18.0'),
                   _src('flathub', 'user', '9.17.0'), _src('FlatPark', 'user', '9.18.0')]
        (proceed, source), shown = self._choose(sources, None)

        self.assertTrue(proceed)
        self.assertEqual(('flathub', 'system'), (source['remote'], source['installation']))  # the default option
        self.assertEqual(4, len(shown['options']))
        self.assertTrue(shown['options'][0].label.startswith('flathub'))  # 9.18.0, 'system' (no preferred level)
        self.assertTrue(shown['options'][-1].label.startswith('fedora'))

    def test_configured_level__hides_the_other_level(self):
        sources = [_src('fedora', 'system', '9.15.0'), _src('flathub', 'user', '9.17.0'),
                   _src('FlatPark', 'user', '9.18.0')]
        (proceed, source), shown = self._choose(sources, 'user')

        self.assertEqual(('user',), shown['levels'])
        self.assertEqual(2, len(shown['options']))
        self.assertEqual('FlatPark', source['remote'])

    def test_rpm_source__shown_with_user_level_and_last(self):
        rpm = {'kind': 'rpm', 'remote': 'rpm-ostree', 'title': None, 'installation': 'system', 'ref': 'calibre',
               'name': 'calibre', 'version': '9.17.0-1.fc45', 'download_size': '31.4 MB'}
        (proceed, source), shown = self._choose([_src('flathub', 'user', '9.18.0')], 'user', rpm=rpm)

        self.assertEqual(2, len(shown['options']))
        self.assertTrue(shown['options'][-1].label.startswith('flatpak.install.sources.rpm'))
        self.assertEqual('flathub', source['remote'])

    def test_rpm_source__ignored_without_flatpak_sources(self):
        rpm = {'kind': 'rpm', 'remote': 'rpm-ostree', 'title': None, 'installation': 'system', 'ref': 'x',
               'name': 'x', 'version': '1', 'download_size': None}
        (proceed, source), _ = self._choose([], 'user', rpm=rpm)
        self.assertTrue(proceed)
        self.assertIsNone(source)

    def test_many_sources__cancelled(self):
        (proceed, source), _ = self._choose([_src('a', 'user', '1'), _src('b', 'user', '1')], 'user', confirm=False)
        self.assertFalse(proceed)
        self.assertIsNone(source)

    def test_user_level_setting__only_user_sources(self):
        self.manager.configman.get_config.return_value = {'installation_level': 'user'}

        with patch(f'{flatpak.__name__}.find_sources', return_value=[]) as find:
            self.manager._choose_source(self.pkg, self.watcher, 'user')

        self.assertEqual(('user',), find.call_args.args[1])

    def test_no_level_setting__all_sources(self):
        with patch(f'{flatpak.__name__}.find_sources', return_value=[]) as find:
            self.manager._choose_source(self.pkg, self.watcher, None)

        self.assertEqual(('user', 'system'), find.call_args.args[1])

    def test_search_remote__user_level_setting(self):
        self.manager.configman.get_config.return_value = {'installation_level': 'user'}

        with patch(f'{flatpak.__name__}.list_remotes', return_value={'system': {'fedora'}, 'user': {'flathub'}}):
            self.assertEqual('user', self.manager._get_search_remote())

    def test_search_remote__system_level_setting(self):
        self.manager.configman.get_config.return_value = {'installation_level': 'system'}

        with patch(f'{flatpak.__name__}.list_remotes', return_value={'system': {'fedora'}, 'user': {'flathub'}}):
            self.assertEqual('system', self.manager._get_search_remote())
