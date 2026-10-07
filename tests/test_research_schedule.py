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
            'page_limit': 6, 'search_pages': 1, 'max_queries': 60,
            'sources': ['maps', 'web', 'instagram', 'facebook'], 'auto_import': True,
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


if __name__ == '__main__':
    unittest.main()
