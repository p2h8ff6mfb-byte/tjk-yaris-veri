import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from tjk.secondary_archive import (
    append_profiles, append_records, parse_horse_profile, parse_results_html, result_page_url,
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
        self.assertEqual(rows[0]["horse_profile_url"], "https://tjkbulten.com/at/123/sample")

    def test_profile_parser_preserves_pedigree_and_history_tables(self):
        html = """
        <h1>SAMPLE HORSE</h1><p>2 y Handikap Puanı 42</p>
        <p>APPROVE - MOTHER / SIRE</p>
        <div>Sahip</div><div>OWNER</div>
        <div>Antrenör</div><div>TRAINER</div>
        <div>Doğum</div><div>2024 / TUR</div>
        <div>Yetiştirici</div><div>BREEDER</div>
        <table><tr><th>Tarih</th><th>Şehir</th><th>Derece</th></tr>
        <tr><td>16.12.2026</td><td>Şanlıurfa</td><td>1.19.14</td></tr></table>
        """
        profile = parse_horse_profile(html, "https://tjkbulten.com/at/123/sample")
        self.assertEqual(profile["horse_name"], "SAMPLE HORSE")
        self.assertTrue(profile["career_tables"])
        self.assertEqual(profile["owner"], "OWNER")
        self.assertEqual(profile["trainer"], "TRAINER")

    def test_profile_archive_deduplicates_per_day_and_keeps_new_snapshots(self):
        profile = {"source_url": "https://tjkbulten.com/at/123/sample",
                   "horse_name": "SAMPLE", "snapshot_date": "2026-12-16"}
        next_day = dict(profile, snapshot_date="2026-12-17")
        with tempfile.TemporaryDirectory() as directory:
            target = str(Path(directory) / "horses.jsonl")
            self.assertEqual(append_profiles([profile], target), 1)
            self.assertEqual(append_profiles([profile], target), 0)
            self.assertEqual(append_profiles([next_day], target), 1)
            saved = [json.loads(line) for line in Path(target).read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(saved), 2)


    def test_result_archive_updates_corrected_rows_without_duplicates(self):
        original = {"source_url": "https://tjkbulten.com/result", "race_number": 1,
                    "row_number": 1, "columns": {"Kg": "58", "Takı": "DB"}}
        corrected = dict(original, columns={"Kg": "57", "Takı": "DB SK"})
        with tempfile.TemporaryDirectory() as directory:
            target = str(Path(directory) / "results.jsonl")
            self.assertEqual(append_records([original], target), 1)
            self.assertEqual(append_records([original], target), 0)
            self.assertEqual(append_records([corrected], target), 1)
            saved = [json.loads(line) for line in Path(target).read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0]["columns"]["Kg"], "57")
            self.assertEqual(saved[0]["columns"]["Takı"], "DB SK")


if __name__ == "__main__":
    unittest.main()
