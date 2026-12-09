from unittest import TestCase
from unittest.mock import patch, Mock

from bauh.gems.ujust import updates

CHECK_OUTPUT = """Note: --check and --preview may be unreliable.  See https://github.com/coreos/rpm-ostree/issues/1579
AvailableUpdate:
        Version: 45.20261120.0 (2026-11-20T04:00:00Z)
         Digest: sha256:0123456789abcdef0123456789abcdef
"""


class CheckSystemTest(TestCase):

    @patch('shutil.which', return_value='/usr/bin/rpm-ostree')
    @patch(f'{updates.__name__}.read_system_status', return_value=('45.20261113.1', None))
    @patch(f'{updates.__name__}._run', return_value=(0, CHECK_OUTPUT))
    def test_check_system__must_return_the_available_version(self, *mocks: Mock):
        res = updates.check_system()
        self.assertEqual(1, len(res))
        self.assertEqual(('45.20261113.1', '45.20261120.0'), (res[0].version, res[0].latest_version))

    @patch('shutil.which', return_value='/usr/bin/rpm-ostree')
    @patch(f'{updates.__name__}.read_system_status', return_value=('45.20261113.1', None))
    @patch(f'{updates.__name__}._run', return_value=(77, 'No updates available.'))
    def test_check_system__must_return_nothing_when_no_update(self, *mocks: Mock):
        self.assertEqual([], updates.check_system())
