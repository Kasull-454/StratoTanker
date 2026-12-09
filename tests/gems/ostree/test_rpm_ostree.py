from unittest import TestCase
from unittest.mock import patch, Mock

from bauh.gems.ostree import rpm_ostree

SEARCH_OUTPUT = """===== Summary & Name Matched =====
neohtop-debuginfo : Debug information for package neohtop

===== Name Matched =====
htop : Interactive process viewer
neohtop : System monitoring on steroids
htop : Interactive process viewer
"""


class RpmOstreeTest(TestCase):

    @patch(f'{rpm_ostree.__name__}._run', return_value=SEARCH_OUTPUT)
    def test_search__must_skip_debug_packages_and_duplicates(self, _run: Mock):
        res = rpm_ostree.search('htop')
        self.assertEqual([('htop', 'Interactive process viewer'), ('neohtop', 'System monitoring on steroids')], res)
        _run.assert_called_once_with(['rpm-ostree', 'search', 'htop'])

    def test_get_booted_and_pending__must_return_staged_deployment_as_pending(self):
        staged, booted = {'staged': True}, {'booted': True}
        self.assertEqual((booted, staged), rpm_ostree.get_booted_and_pending({'deployments': [staged, booted]}))

    def test_get_booted_and_pending__must_return_no_pending_when_booted_is_first(self):
        booted = {'booted': True}
        self.assertEqual((booted, None), rpm_ostree.get_booted_and_pending({'deployments': [booted, {}]}))

    def test_get_layered__must_include_local_packages(self):
        dep = {'requested-packages': ['htop'], 'requested-local-packages': ['foo-1.0-1.x86_64']}
        self.assertEqual(['htop', 'foo-1.0-1.x86_64'], rpm_ostree.get_layered(dep))


class RepoqueryTest(TestCase):

    def test_parse_repoquery__prefers_the_machine_arch(self):
        output = 'calibre|9.17.0-1.fc45|31427860|i686\ncalibre|9.17.0-1.fc45|31427860|x86_64\n'
        self.assertEqual({'name': 'calibre', 'version': '9.17.0-1.fc45', 'download_size': '31.4 MB'},
                         rpm_ostree.parse_repoquery(output, 'x86_64'))

    def test_parse_repoquery__noarch(self):
        self.assertEqual('noarch-pkg', rpm_ostree.parse_repoquery('noarch-pkg|1-1|10|noarch', 'x86_64')['name'])

    def test_parse_repoquery__not_found(self):
        self.assertIsNone(rpm_ostree.parse_repoquery('', 'x86_64'))
