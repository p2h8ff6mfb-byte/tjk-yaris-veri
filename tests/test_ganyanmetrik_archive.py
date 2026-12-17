import json
import tempfile
import unittest
from pathlib import Path

from tjk.ganyanmetrik_archive import (append_profiles, append_workout_rows, parse_profile, parse_result_day, parse_results_index, select_backfill_pages)


class GanyanMetrikArchiveTests(unittest.TestCase):
    def test_preserves_career_and_workout_tables(self):
        html = """
        <h1>TEST HORSE</h1>
        <table><tr><th>Tarih</th><th>Hipodrom</th><th>Mesafe</th><th>Jokey</th><th>Kilo</th><th>Derece</th></tr>
        <tr><td>01.12.2026</td><td>İstanbul</td><td>1400</td><td>A. JOKEY</td><td>58</td><td>1.24.50</td></tr></table>
        <table><tr><th>Tarih</th><th>İdman</th><th>1000</th><th>800</th><th>600</th><th>400</th><th>Pist</th></tr>
        <tr><td>28.11.2026</td><td>Galop Rahat</td><td>1.03.00</td><td></td><td>38.00</td><td>24.50</td><td>Kum</td></tr></table>
        """
        profile = parse_profile(html, "https://www.ganyanmetrik.com/at/test-horse-123")
        self.assertEqual(profile["horse_name"], "TEST HORSE")
        self.assertEqual([x["kind"] for x in profile["tables"]], ["career", "workouts"])
        self.assertEqual(profile["tables"][1]["rows"][0]["400"], "24.50")


    def test_discovers_date_venue_pages_from_results_index(self):
        html = '<a href="/y/adana/2026-12-16">Adana 16 Aralık</a><a href="/y/istanbul/2026-12-16">İstanbul</a>'
        rows = parse_results_index(html)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["race_date"], "2026-12-16")

    def test_accepts_absolute_and_trailing_slash_archive_links(self):
        html = '<a href="https://www.ganyanmetrik.com/y/istanbul/2026-12-16/">İstanbul</a>'
        rows = parse_results_index(html)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["race_date"], "2026-12-16")
        daily = '<a href="https://www.ganyanmetrik.com/at/horse-one-12/">HORSE ONE</a>'
        result = parse_result_day(daily, "https://www.ganyanmetrik.com/y/istanbul/2026-12-16")
        self.assertEqual(len(result["horses"]), 1)

    def test_extracts_all_horse_profile_links_from_daily_results(self):
        html = '<h1>Adana 16 Aralık</h1><a href="/at/horse-one-12">HORSE ONE</a><a href="/at/horse-two-13">HORSE TWO</a>'
        result = parse_result_day(html, "https://www.ganyanmetrik.com/y/adana/2026-12-16")
        self.assertEqual(len(result["horses"]), 2)
        self.assertEqual(result["horses"][0]["horse_name"], "HORSE ONE")


    def test_backfill_selects_oldest_unarchived_dates_in_bounded_batches(self):
        index = [
            {"source_url": f"https://www.ganyanmetrik.com/y/ankara/2026-12-0{d}",
             "race_date": f"2026-12-0{d}"} for d in (1, 2, 3, 4)
        ]
        selected = select_backfill_pages(index, {index[0]["source_url"]}, max_days=2)
        self.assertEqual({x["race_date"] for x in selected}, {"2026-12-02", "2026-12-03"})

    def test_backfill_refreshes_latest_dates_after_history_is_archived(self):
        index = [
            {"source_url": f"https://www.ganyanmetrik.com/y/ankara/2026-12-0{d}",
             "race_date": f"2026-12-0{d}"} for d in (1, 2, 3, 4)
        ]
        selected = select_backfill_pages(index, {x["source_url"] for x in index}, max_days=2)
        self.assertEqual({x["race_date"] for x in selected}, {"2026-12-03", "2026-12-04"})


    def test_flattens_workout_rows_and_deduplicates_snapshots(self):
        profile = {
            "source_url": "https://www.ganyanmetrik.com/at/test-horse-123",
            "horse_name": "TEST HORSE", "snapshot_date": "2026-12-17",
            "tables": [{"kind": "workouts", "headers": ["Tarih", "800", "400"],
                        "rows": [{"Tarih": "16.12.2026", "800": "50.00", "400": "24.00"}]},
                       {"kind": "career", "rows": [{"Tarih": "01.12.2026"}]}]
        }
        with tempfile.TemporaryDirectory() as directory:
            target = str(Path(directory) / "workouts.jsonl")
            self.assertEqual(append_workout_rows([profile], target), 1)
            self.assertEqual(append_workout_rows([profile], target), 0)
            saved = [json.loads(x) for x in Path(target).read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0]["workout"]["800"], "50.00")
            self.assertEqual(saved[0]["horse_name"], "TEST HORSE")

    def test_rejects_non_profile_url(self):
        with self.assertRaises(ValueError):
            parse_profile("<h1>test</h1>", "https://www.ganyanmetrik.com/")

    def test_archive_deduplicates_per_day_but_keeps_new_profile_snapshots(self):
        profile = {"source_url": "https://www.ganyanmetrik.com/at/test-horse-123",
                   "horse_name": "TEST HORSE", "tables": [], "snapshot_date": "2026-12-16"}
        next_day = dict(profile, snapshot_date="2026-12-17")
        with tempfile.TemporaryDirectory() as directory:
            target = str(Path(directory) / "ganyanmetrik.jsonl")
            self.assertEqual(append_profiles([profile], target), 1)
            self.assertEqual(append_profiles([profile], target), 0)
            self.assertEqual(append_profiles([next_day], target), 1)
            saved = [json.loads(x) for x in Path(target).read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(saved), 2)
            self.assertEqual({x["snapshot_date"] for x in saved}, {"2026-12-16", "2026-12-17"})

if __name__ == "__main__":
    unittest.main()
