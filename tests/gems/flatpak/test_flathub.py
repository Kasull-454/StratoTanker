from unittest import TestCase

from bauh.gems.flatpak import flathub

V2 = {'id': 'org.example.App', 'name': 'Example', 'summary': 'An example', 'icon': 'https://dl/icon.png',
      'developer_name': 'Someone', 'project_license': 'GPL-3.0', 'categories': ['AudioVideo', 'Player'],
      'urls': {'homepage': 'https://example.org', 'donation': None},
      'releases': [{'version': '2.1', 'timestamp': '1786492800'}],
      'screenshots': [{'sizes': [{'width': '1920', 'src': 'https://dl/big.png'},
                                 {'width': '752', 'src': 'https://dl/752.png'}, {'width': '1248', 'src': 'https://dl/1248.png'},
                                 {'width': '624', 'src': 'https://dl/624.png'}]}]}


class FlathubTest(TestCase):

    def test_to_v1(self):
        v1 = flathub.to_v1(V2)
        self.assertEqual('Example', v1['name'])
        self.assertEqual('https://dl/icon.png', v1['iconMobileUrl'])
        self.assertEqual('2.1', v1['currentReleaseVersion'])
        self.assertEqual('2026-08-12T00:00:00.000Z', v1['currentReleaseDate'])
        self.assertEqual([{'name': 'AudioVideo'}, {'name': 'Player'}], v1['categories'])
        self.assertEqual('https://example.org', v1['homepageUrl'])
        self.assertNotIn('donationUrl', v1)
        self.assertEqual([{'imgDesktopUrl': 'https://dl/1248.png'}], v1['screenshots'])
