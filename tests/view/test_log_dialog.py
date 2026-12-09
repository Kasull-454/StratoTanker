import os
import tempfile
from unittest import TestCase

from bauh.view.qt.log_dialog import read_operation_log


class ReadOperationLogTest(TestCase):

    def test_log_followed_by_summary(self):
        with tempfile.TemporaryDirectory() as d:
            log, summary = f'{d}/u.log', f'{d}/u_summary.txt'

            with open(log, 'w') as f:
                f.write('error: could not compile\n')

            with open(summary, 'w') as f:
                f.write('Upgrade summary\n')

            self.assertEqual('error: could not compile\n\nUpgrade summary', read_operation_log(log, summary))

    def test_missing_files__fallback(self):
        self.assertEqual('console text', read_operation_log('/nonexistent.log', None, fallback='console text'))
