import unittest
from datetime import datetime, timezone

from research_schedule import plan


NOW = datetime(2026, 10, 6, 12, 0, tzinfo=timezone.utc)


def config(**changes):
    value = {
        'enabled': True, 'research_enabled': True,
        'research_interval_hours': 24, 'research_limit': 5,
        'city': 'Osasco', 'segment': 'Barbearias',
    }
    value.update(changes)
    return value


class ResearchScheduleTests(unittest.TestCase):
    def test_due_plan_has_bounded_discovery_request_and_utc_next_time(self):
        result = plan(config(), [], now=NOW)
        self.assertTrue(result['due'])
        self.assertEqual(result['request'], {
            'city': 'Osasco', 'segment': 'Barbearias', 'limit': 5,
            'neighborhood': 'Centro',
            'page_limit': 6, 'search_pages': 1, 'max_queries': 60,
            'sources': ['maps', 'web', 'instagram', 'facebook'], 'auto_import': True,
            'use_registry': True, 'probe_domains': True,
        })
        self.assertEqual(result['next_at'], '2026-10-07T12:00:00+00:00')

    def test_global_and_research_pauses_do_not_create_requests(self):
        for changes, reason in (
            ({'enabled': False}, 'global'),
            ({'research_enabled': False}, 'programada'),
        ):
            with self.subTest(changes=changes):
                result = plan(config(**changes), [], now=NOW)
                self.assertFalse(result['due'])
                self.assertIsNone(result['request'])
                self.assertIn(reason, result['reason'])

    def test_future_schedule_and_active_jobs_defer(self):
        future = '2026-10-06T13:00:00+00:00'
        result = plan(config(next_research_at=future), [], now=NOW)
        self.assertFalse(result['due'])
        self.assertEqual(result['next_at'], future)
        for status in ('queued', 'running', 'cancelling'):
            with self.subTest(status=status):
                result = plan(config(), [{'status': status}], now=NOW)
                self.assertFalse(result['due'])
                self.assertIsNone(result['request'])

    def test_invalid_ranges_dates_and_missing_location_fail_closed(self):
        for changes in (
            {'research_interval_hours': 5}, {'research_interval_hours': 169},
            {'research_limit': 0}, {'research_limit': 21},
            {'next_research_at': 'tomorrow'}, {'city': ''}, {'segment': ''},
            {'research_enabled': 1},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                plan(config(**changes), [], now=NOW)

    def test_osasco_neighborhood_rotates_using_search_history(self):
        first = plan(config(), [], now=NOW)
        self.assertEqual(first['request']['neighborhood'], 'Centro')
        history = [
            {'city': 'Osasco', 'neighborhood': 'Centro', 'created_at': '2026-10-06T12:00:00Z'},
            {'city': 'Osasco, SP', 'neighborhood': 'Presidente Altino', 'created_at': '2026-10-05T12:00:00Z'},
            {'city': 'Barueri', 'neighborhood': 'Bela Vista', 'created_at': '2026-10-06T13:00:00Z'},
        ]
        result = plan(config(), history, now=NOW)
        self.assertEqual(result['request']['neighborhood'], 'Bela Vista')

        all_visited = history + [
            {'city': 'Osasco', 'neighborhood': 'Bela Vista', 'created_at': '2026-10-04T12:00:00Z'},
            {'city': 'Osasco', 'neighborhood': 'Vila Yara', 'created_at': '2026-10-03T12:00:00Z'},
            {'city': 'Osasco', 'neighborhood': 'Quitaúna', 'created_at': '2026-10-02T12:00:00Z'},
        ]
        result = plan(config(), all_visited, now=NOW)
        self.assertEqual(result['request']['neighborhood'], 'Quitaúna')

    def test_non_osasco_schedule_keeps_general_search(self):
        result = plan(config(city='Barueri'), [], now=NOW)
        self.assertNotIn('neighborhood', result['request'])

    def test_legacy_jobs_without_neighborhood_do_not_break_rotation(self):
        result = plan(config(), [{'city': 'Osasco', 'created_at': '2026-10-06T11:00:00Z'}], now=NOW)
        self.assertEqual(result['request']['neighborhood'], 'Centro')


if __name__ == '__main__':
    unittest.main()
