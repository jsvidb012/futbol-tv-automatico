import copy
import json
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from update import refresh


class SnapshotRecovery(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 11, 20, tzinfo=timezone.utc)
        self.match = {'id': 'example', 'home': 'Equipo A', 'away': 'Equipo B',
                      'day': '2026-12-10', 'score': [2, 1], 'channels': ['Canal de prueba']}
        self.table = {'columns': ['Pos.', 'Equipo'], 'rows': [[1, 'Equipo A']]}
        self.snapshot = {
            'parts': {'copa:matches': [self.match]}, 'tables': {'laliga': self.table},
            'sources': {'copa:matches': {'updated': '2026-12-10T20:00:00+00:00'}},
        }
        self.feeds = {
            'copa:matches': ('Partidos de prueba', 'fake:matches', json.loads, 1),
            'laliga:table': ('Tabla de prueba', 'fake:table', json.loads, 1),
        }

    def test_partial_failure_retains_the_original(self):
        table = {'columns': ['Pos.', 'Equipo'], 'rows': [[1, 'Equipo B']]}

        def fetch(url):
            if url == 'fake:matches':
                raise TimeoutError('Simulado')
            return json.dumps(table)

        with patch('update.feeds_for', return_value=self.feeds):
            self.assertEqual(refresh(self.snapshot, self.now, fetch), 1)
        self.assertEqual(self.snapshot['matches']['copa'], [self.match])
        self.assertEqual(self.snapshot['tables']['laliga'], table)
        source = self.snapshot['sources']['copa:matches']
        self.assertEqual(source['updated'], '2026-12-10T20:00:00+00:00')
        self.assertIn('TimeoutError', source['error'])

    def test_invalid_responses_keep_both_datasets(self):
        before = copy.deepcopy(self.snapshot)
        with patch('update.feeds_for', return_value=self.feeds):
            self.assertEqual(refresh(self.snapshot, self.now, lambda _: '[]'), 0)
        self.assertEqual(self.snapshot['parts'], before['parts'])
        self.assertEqual(self.snapshot['tables'], before['tables'])
        self.assertEqual(self.snapshot['successfulSources'], 0)


if __name__ == '__main__':
    unittest.main()
