import unittest
from datetime import date
from unittest.mock import patch

from tjk.daily_archive import archive_date_range, _get
import requests


class DateRangeArchiveTests(unittest.TestCase):
    @patch("tjk.daily_archive.archive_date")
    def test_inclusive_date_range_and_batch_limit(self, archive):
        archive.side_effect = lambda day, path, delay, session: {
            "date": day.isoformat(), "venues_discovered": 2,
            "pdfs_found": 3, "pdfs_archived": 1, "pdfs_duplicate": 2,
            "errors": [],
        }
        report = archive_date_range(
            date(2026, 1, 1), date(2026, 1, 5), "archive.jsonl",
            delay_seconds=0, max_days=2,
        )
        self.assertEqual([c.args[0] for c in archive.call_args_list],
                         [date(2026, 1, 1), date(2026, 1, 2)])
        self.assertEqual(report["days_processed"], 2)
        self.assertEqual(report["days_remaining"], 3)
        self.assertEqual(report["totals"]["pdfs_archived"], 2)

    def test_get_fails_fast_on_rate_limit(self):
        class LimitedResponse:
            status_code = 429
            def raise_for_status(self):
                raise requests.HTTPError("429 Too Many Requests")
        class FakeSession:
            def __init__(self):
                self.calls = 0
            def get(self, url, timeout):
                self.calls += 1
                return LimitedResponse()
        session = FakeSession()
        with self.assertRaises(requests.HTTPError):
            _get(session, "https://www.tjk.org/test", delay_seconds=0)
        self.assertEqual(session.calls, 1)

    def test_rejects_reversed_range(self):
        with self.assertRaises(ValueError):
            archive_date_range(date(2026, 1, 2), date(2026, 1, 1), "archive.jsonl")


if __name__ == "__main__":
    unittest.main()
