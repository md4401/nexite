import unittest
from datetime import datetime, timezone

from operations import operational_health


class OperationalHealthTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 10, 8, 15, 0, tzinfo=timezone.utc)

    def test_includes_actionable_tasks_research_and_unpublished_paid_orders(self):
        result = operational_health(
            [
                {'id': 't1', 'lead_id': 'lead-1', 'kind': 'checkout', 'status': 'blocked', 'created_at': '2026-10-08T14:00:00Z',
                 'error': 'Configure VITRINE_LIVE secret-value'},
                {'id': 't2', 'kind': 'reply', 'status': 'reconcile', 'created_at': '2026-10-08T14:30:00Z'},
                {'id': 't3', 'kind': 'prepare', 'status': 'queued', 'created_at': '2026-10-08T13:00:00Z'},
            ],
            [
                {'id': 'j1', 'status': 'queued', 'phase': 'Preparando pesquisa', 'queued_at': '2026-10-08T14:00:00Z'},
                {'id': 'j2', 'status': 'queued', 'phase': 'Pesquisa pausada para continuar', 'queued_at': '2026-10-08T12:00:00Z'},
                {'id': 'j3', 'status': 'running', 'lease_until': '2026-10-08T14:55:00Z', 'created_at': '2026-10-08T13:00:00Z'},
                {'id': 'j4', 'status': 'running', 'lease_until': '2026-10-08T15:10:00Z', 'created_at': '2026-10-08T12:00:00Z'},
            ],
            [
                {'id': 'o1', 'status': 'paid', 'paid_at': '2026-10-08T14:45:00Z'},
                {'id': 'o2', 'status': 'published', 'paid_at': '2026-10-08T13:00:00Z'},
            ],
            self.now,
        )

        self.assertEqual(result['status'], 'attention')
        self.assertEqual(result['counts'], {'tasks': 2, 'jobs': 2, 'orders': 1, 'actionable': 5})
        self.assertEqual({item['id'] for item in result['items']}, {'t1', 't2', 'j1', 'j3', 'o1'})
        config_task = next(item for item in result['items'] if item.get('id') == 't1')
        self.assertEqual(config_task['error'], 'configuração')
        self.assertEqual(config_task['lead_id'], 'lead-1')
        self.assertNotIn('secret-value', str(result))
        self.assertEqual(next(item for item in result['items'] if item.get('id') == 'o1')['age_seconds'], 900)

    def test_clean_state_has_no_incidents_and_invalid_timestamps_are_safe(self):
        result = operational_health(
            [{'status': 'done', 'created_at': 'invalid'}],
            [{'status': 'queued', 'phase': 'Pesquisa pausada para continuar', 'created_at': 'invalid'}],
            [{'status': 'published'}], self.now)
        self.assertEqual(result, {'status': 'ok', 'counts': {'tasks': 0, 'jobs': 0, 'orders': 0, 'actionable': 0}, 'items': []})


if __name__ == '__main__':
    unittest.main()
