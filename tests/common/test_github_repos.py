import os
import tempfile
from unittest import TestCase
from unittest.mock import patch, Mock

from bauh.commons import github_repos


class GithubReposTest(TestCase):

    def test_parse(self):
        self.assertEqual('localsend/localsend', github_repos.parse('localsend/localsend'))
        self.assertEqual('owner/repo', github_repos.parse('https://github.com/owner/repo'))
        self.assertEqual('owner/repo', github_repos.parse('github.com/owner/repo.git/'))
        self.assertEqual('owner/my.repo-x', github_repos.parse(' https://www.github.com/owner/my.repo-x#readme '))
        self.assertIsNone(github_repos.parse('just-a-name'))
        self.assertIsNone(github_repos.parse(''))

    def test_is_asset_of(self):
        self.assertTrue(github_repos.is_asset_of('appimage', 'App-1.0-x86_64.AppImage', 'x86_64'))
        self.assertFalse(github_repos.is_asset_of('appimage', 'app.flatpak', 'x86_64'))
        self.assertTrue(github_repos.is_asset_of('flatpak', 'app.flatpak', 'x86_64'))
        self.assertFalse(github_repos.is_asset_of('appimage', 'app.AppImage.zsync', 'x86_64'))
        self.assertFalse(github_repos.is_asset_of('appimage', 'App-1.0-aarch64.AppImage', 'x86_64'))
        self.assertTrue(github_repos.is_asset_of('appimage', 'App-1.0-aarch64.AppImage', 'aarch64'))

    def test_pick_asset__same_file_of_the_new_release(self):
        assets = [{'name': 'App-2.0-x86_64.AppImage'}, {'name': 'App-lite-2.0-x86_64.AppImage'}]
        self.assertEqual('App-lite-2.0-x86_64.AppImage',
                         github_repos.pick_asset('appimage', assets, 'App-lite-1.9.3-x86_64.AppImage')['name'])
        self.assertEqual('App-2.0-x86_64.AppImage', github_repos.pick_asset('appimage', assets, None)['name'])

    def test_list_and_updates(self):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(github_repos, 'FILE', os.path.join(folder, 'repos.json')), \
                patch.object(github_repos, 'CACHE_FILE', os.path.join(folder, 'cache', 'releases.json')):
            self.assertTrue(github_repos.add('owner/app', 'appimage'))
            self.assertFalse(github_repos.add('Owner/App', 'appimage'))  # already there
            github_repos.installed('owner/app', 'appimage', package='App', tag='v1', asset='App-1-x86_64.AppImage')
            github_repos.add('owner/off', 'appimage')
            github_repos.installed('owner/off', 'appimage', package='Off', tag='v1', asset='Off.AppImage')
            github_repos.set_enabled('owner/off', 'appimage', False)

            http = Mock()
            http.get_json.side_effect = lambda url, headers: \
                {'tag_name': 'v2', 'assets': [{'name': 'App-2-x86_64.AppImage', 'browser_download_url': 'u2'},
                                              {'name': 'Off.AppImage', 'browser_download_url': 'o2'}]} \
                if url.endswith('/latest') else []
            self.assertEqual({'App': ('v2', 'u2', 'App-2-x86_64.AppImage')}, github_repos.updates('appimage', http))

            calls = http.get_json.call_count
            github_repos.updates('appimage', http)
            self.assertEqual(calls, http.get_json.call_count)  # cached in a file, for the other processes too

            github_repos.upgraded('appimage', 'App', 'v2', 'App-2-x86_64.AppImage')
            self.assertEqual({}, github_repos.updates('appimage', http))

            github_repos.remove('owner/app', 'appimage')
            self.assertEqual(['owner/off'], [e['repo'] for e in github_repos.of_kind('appimage')])
