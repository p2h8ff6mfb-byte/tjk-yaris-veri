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
    parse_result_runners,
    append_runner_archive,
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

    def test_parse_runner_rows_preserves_source_and_race_context(self):
        sample = """1. KOŞU
1 1 FAST HORSE 4y d a 58 JOCKEY NAME 1.23.45
2 4 BLUE STAR 5y a k 55 OTHER JOCKEY 1.24.10
2. KOŞU
1 3 THIRD HORSE 3y d e 57 RIDER
"""
        rows = parse_result_runners(sample, "https://medya-cdn.tjk.org/sample.pdf")
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["horse_name"], "FAST HORSE")
        self.assertEqual(rows[0]["race_number"], 1)
        self.assertEqual(rows[1]["start_number"], 4)
        self.assertEqual(rows[2]["race_number"], 2)
        self.assertIn("raw_line", rows[0])
        self.assertEqual(rows[0]["parse_status"], "partial")


    def test_runner_archive_writes_valid_jsonl_and_deduplicates(self):
        rows = [
            {"source_url": "https://medya-cdn.tjk.org/sample.pdf", "page_number": 1,
             "line_number": 8, "horse_name": "FAST HORSE"},
            {"source_url": "https://medya-cdn.tjk.org/sample.pdf", "page_number": 1,
             "line_number": 9, "horse_name": "BLUE STAR"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            target = str(Path(directory) / "runners.jsonl")
            self.assertEqual(append_runner_archive(rows, target), 2)
            self.assertEqual(append_runner_archive(rows, target), 0)
            import json
            saved = [json.loads(line) for line in Path(target).read_text(encoding="utf-8").splitlines()]
            self.assertEqual([row["horse_name"] for row in saved], ["FAST HORSE", "BLUE STAR"])
            self.assertEqual(len(saved), 2)

    def test_pdf_record_includes_runner_level_rows(self):
        from unittest.mock import patch
        from io import BytesIO
        class FakePage:
            def extract_text(self):
                return "1. KOŞU\n1 1 FAST HORSE 4y d a 58 JOCKEY"
        class FakeReader:
            def __init__(self, _):
                self.pages = [FakePage()]
        with patch("tjk.pdf_archive.PdfReader", FakeReader):
            record = extract_result_pdf(b"%PDF-test", "https://medya-cdn.tjk.org/sample.pdf")
        self.assertEqual(record["runners"][0]["horse_name"], "FAST HORSE")


if __name__ == "__main__":
    unittest.main()
