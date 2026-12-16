import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from tjk.secondary_archive import (
    VENUES, append_records, parse_results_html, result_page_url,
)


class SecondaryArchiveTests(unittest.TestCase):
    def test_builds_historical_result_url(self):
        self.assertEqual(
            result_page_url(date(2026, 12, 16), "sanliurfa"),
            "https://tjkbulten.com/sonuclar/16-aralik-2026/sanliurfa",
        )

    def test_rejects_unknown_venue(self):
        with self.assertRaises(ValueError):
            result_page_url(date(2026, 12, 16), "unknown")

    def test_parses_runner_rows_and_keeps_source_provenance(self):
        html = """
        <table>
          <tr><th>S</th><th>At</th><th>Yaş</th><th>Kg</th><th>Jokey</th><th>Drce</th><th>Gny</th><th>Agf</th></tr>
          <tr><td>1</td><td><a href="/at/123/sample">SAMPLE HORSE(4)</a></td>
          <td>4y a a</td><td>58</td><td>J.DOE</td><td>1.24.50</td><td>3.20</td><td>25.0</td></tr>
        </table>
        """
        url = "https://tjkbulten.com/sonuclar/16-aralik-2026/sanliurfa"
        rows = parse_results_html(html, url, date(2026, 12, 16), "sanliurfa")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["horse_name"], "SAMPLE HORSE(4)")
        self.assertEqual(rows[0]["columns"]["Drce"], "1.24.50")
        self.assertEqual(rows[0]["source_url"], url)
        self.assertEqual(rows[0]["parse_status"], "raw_table_mapped")

    def test_jsonl_archive_deduplicates(self):
        row = {"source_url": "https://example.test/results", "race_number": 1,
               "row_number": 1, "horse_name": "SAMPLE"}
        with tempfile.TemporaryDirectory() as directory:
            target = str(Path(directory) / "archive.jsonl")
            self.assertEqual(append_records([row], target), 1)
            self.assertEqual(append_records([row], target), 0)
            saved = [json.loads(line) for line in Path(target).read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0]["horse_name"], "SAMPLE")


if __name__ == "__main__":
    unittest.main()
