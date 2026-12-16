import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

import requests

from tjk.pdf_archive import (
    append_pdf_archive,
    fetch_result_pdf,
    validate_pdf_url,
    extract_result_pdf,
)


class ResultPdfTests(unittest.TestCase):
    def test_only_official_https_host_is_allowed(self):
        validate_pdf_url("https://medya-cdn.tjk.org/raporftp/sample.pdf")
        with self.assertRaises(ValueError):
            validate_pdf_url("http://medya-cdn.tjk.org/sample.pdf")
        with self.assertRaises(ValueError):
            validate_pdf_url("https://example.com/sample.pdf")

    def test_append_archive_deduplicates_by_checksum(self):
        record = {"sha256": "abc123", "text": "race results"}
        with tempfile.TemporaryDirectory() as directory:
            target = str(Path(directory) / "results.jsonl")
            self.assertTrue(append_pdf_archive(record, target))
            self.assertFalse(append_pdf_archive(record, target))
            self.assertEqual(len(Path(target).read_text(encoding="utf-8").splitlines()), 1)

    def test_rejects_non_pdf_bytes(self):
        with self.assertRaises(ValueError):
            extract_result_pdf(b"not a pdf", "https://medya-cdn.tjk.org/sample.pdf")

    def test_pdf_fetch_retries_rate_limit_then_stops_after_bound(self):
        class LimitedResponse:
            status_code = 429
            headers = {"Retry-After": "0"}

            @staticmethod
            def raise_for_status():
                raise requests.HTTPError("429 Too Many Requests")

        class FakeSession:
            def __init__(self):
                self.headers = {}
                self.calls = 0

            def get(self, url, timeout):
                self.calls += 1
                return LimitedResponse()

        session = FakeSession()
        with patch("tjk.pdf_archive.time.sleep"):
            with self.assertRaises(requests.HTTPError):
                fetch_result_pdf(
                    "https://medya-cdn.tjk.org/sample.pdf",
                    session=session,
                    delay_seconds=0,
                    max_attempts=2,
                )
        self.assertEqual(session.calls, 2)


if __name__ == "__main__":
    unittest.main()
