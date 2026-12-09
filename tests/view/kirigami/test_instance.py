import os
import tempfile
from unittest import TestCase
from unittest.mock import patch

from PyQt6.QtCore import QCoreApplication, Qt

from bauh.view.kirigami.instance import Instance, send


class InstanceTest(TestCase):

    def setUp(self):
        self.app = QCoreApplication.instance() or QCoreApplication([])
        self.folder = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {'XDG_RUNTIME_DIR': self.folder.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.folder.cleanup()

    def test_only_one_and_it_receives_the_commands(self):
        self.assertFalse(send('app', 'show'))

        first, second, received = Instance('app'), Instance('app'), []
        first.received.connect(lambda *args: received.append(args), Qt.ConnectionType.DirectConnection)
        self.assertTrue(first.claim_or_send('show'))
        self.assertFalse(second.claim_or_send('updates', 'token'))
        self.assertTrue(send('app', 'settings'))
        self.assertTrue(send('app', 'settings'))  # the previous one was handled
        self.assertEqual([('updates', 'token'), ('settings', '')], received[:2])

        first.close()
        self.assertFalse(send('app', 'show'))
        self.assertTrue(second.claim())
        second.close()

    def test_a_socket_left_by_a_crash_does_not_matter(self):
        with open(os.path.join(self.folder.name, f'app-{os.getuid()}.sock'), 'w'):
            pass

        instance = Instance('app')
        self.assertTrue(instance.claim())
        instance.close()

    def test_invalid_messages_do_not_stop_it(self):
        import socket
        instance = Instance('app')
        self.assertTrue(instance.claim())

        for data in (b'nothing\n', b'[]\n', b'\xff\n'):
            with socket.socket(socket.AF_UNIX) as client:
                client.connect(os.path.join(self.folder.name, f'app-{os.getuid()}.sock'))
                client.sendall(data)

        self.assertTrue(send('app', 'show'))
        instance.close()

    def test_it_starts_anyway_without_a_socket(self):
        with patch.object(Instance, '_start_server', side_effect=OSError('AF_UNIX path too long')), \
                patch('traceback.print_exc'):
            first, second = Instance('app'), Instance('app')
            self.assertTrue(first.claim())
            self.assertTrue(second.claim())
