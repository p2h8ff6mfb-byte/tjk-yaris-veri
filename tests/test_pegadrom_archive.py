import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from tjk.pegadrom_archive import (
    append_profiles, append_workout_rows, parse_profile, parse_profile_links, select_profiles_for_refresh,
    parse_galop_page_links, parse_galop_page, append_galop_records,
)


# Regression guard: workout rows may be split across separate lines.
class PegadromArchiveTests(unittest.TestCase):
    def test_discovers_numeric_profile_ids_from_index(self):
        html = '<a href="/at/111631?tab=galop">HORSE</a><a href="https://www.pegadrom.com/at/106382/">OTHER</a>'
        links = parse_profile_links(html, "https://www.pegadrom.com/atlar")
        self.assertEqual(links, ["https://www.pegadrom.com/at/106382", "https://www.pegadrom.com/at/111631"])

    def test_rejects_untrusted_index_url(self):
        with self.assertRaises(ValueError):
            parse_profile_links('<a href="/at/1">x</a>', "https://example.com/atlar")

    def test_parses_pedigree_career_and_detailed_workout_table(self):
        html = """
        <h1>BİR KARA VEDAT</h1>
        <p>♂ GOOD CURRY × ♀ LADY BOURBON / EXPANSION (USA)</p>
        <table><tr><th>Tarih</th><th>Hipodrom</th><th>Mesafe</th><th>Sıra</th></tr>
        <tr><td>19.11.2026</td><td>Adana</td><td>1200m</td><td>1</td></tr></table>
        <table><tr><th>Tarih</th><th>Merkez</th><th>Çalışma</th><th>Pist</th><th>Pist durumu</th><th>Çaba</th><th>Mesafe</th><th>Süre</th><th>Ara dereceler</th></tr>
        <tr><td>19.11.2026</td><td>Adana</td><td>Galop</td><td>Kum</td><td>NEMLİ</td><td>Rahat</td><td>600m</td><td>0.38.20</td><td>400m: 0.25.20</td></tr></table>
        """
        profile = parse_profile(html, "https://www.pegadrom.com/at/111631?tab=galop")
        self.assertEqual(profile["horse_name"], "BİR KARA VEDAT")
        self.assertIn("GOOD CURRY", profile["pedigree_text"])
        self.assertEqual([t["kind"] for t in profile["tables"]], ["career", "workouts"])
        self.assertEqual(profile["tables"][1]["rows"][0]["Pist durumu"], "NEMLİ")


    def test_refreshes_new_and_stale_profiles_only(self):
        discovered = {"https://www.pegadrom.com/at/1",
                      "https://www.pegadrom.com/at/2",
                      "https://www.pegadrom.com/at/3"}
        latest = {
            "https://www.pegadrom.com/at/1": "2026-12-17",
            "https://www.pegadrom.com/at/2": "2026-12-01",
        }
        self.assertEqual(
            select_profiles_for_refresh(discovered, latest, date(2026, 12, 17), 7),
            ["https://www.pegadrom.com/at/2", "https://www.pegadrom.com/at/3"],
        )

    def test_detects_turkish_galop_headers(self):
        html = """
        <h1>AT TEST</h1>
        <table><tr><th>Tarih</th><th>Merkez</th><th>Çalışma</th><th>Pist</th>
        <th>Pist Durumu</th><th>İç/Dış</th><th>Efor</th><th>Kilo/AP</th>
        <th>Mesafe</th><th>Süre</th><th>Ara Dereceler</th><th>Kaynak</th></tr>
        <tr><td>17.12.2026</td><td>Ankara</td><td>Galop</td><td>Kum</td>
        <td>Normal</td><td>İç</td><td>Rahat</td><td>55</td><td>800</td>
        <td>0.52</td><td>400: 0.25</td><td>TJK</td></tr></table>
        """
        profile = parse_profile(html, "https://www.pegadrom.com/at/777")
        self.assertEqual(profile["tables"][0]["kind"], "workouts")


    def test_discovers_daily_galop_race_pages(self):
        html = """
        <a href="/galoplar/2026-12-17/istanbul/1-kosu">1 17:15</a>
        <a href="https://www.pegadrom.com/galoplar/2026-12-17/adana/2-kosu">2 17:45</a>
        <a href="/at/111631">horse</a>
        """
        self.assertEqual(
            parse_galop_page_links(html),
            ["https://www.pegadrom.com/galoplar/2026-12-17/adana/2-kosu",
             "https://www.pegadrom.com/galoplar/2026-12-17/istanbul/1-kosu"],
        )

    def test_parses_daily_galop_rows_and_runner_context(self):
        html = """
        <div class="horse-card">
          <a href="/at/111631">KIMDRAKA</a>
          <div>MUHAMMED MİR BİLGİN / 60 kg / Son: K8C9K5</div>
          <div>100 A+</div>
          <div>Son 0.22.20 En iyi 0.22.20 İstikrar 82</div>
          <div>10.12.2026 0.22.20 400m</div>
          <div>İstanbul / Sentetik / Sprint / HAFİF / Rahat</div>
          <div>400: 0.22.20</div>
          <div>05.12.2026 0.48.20 800m</div>
          <div>İstanbul / Sentetik / Galop / Rahat</div>
          <div>800: 0.48.20 / 400: 0.24.20</div>
        </div>
        """
        records = parse_galop_page(
            html, "https://www.pegadrom.com/galoplar/2026-12-17/istanbul/1-kosu")
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["horse_name"], "KIMDRAKA")
        self.assertEqual(records[0]["jockey"], "MUHAMMED MİR BİLGİN")
        self.assertEqual(records[0]["carried_weight"], "60")
        self.assertEqual(records[0]["workout_date"], "2026-12-10")
        self.assertEqual(records[1]["distance_m"], 800)
        self.assertEqual(records[1]["split_times"]["400m"], "0.24.20")

    def test_parses_galop_rows_when_time_metadata_and_splits_are_separate_lines(self):
        html = """
        <div class="horse-card">
          <a href="/at/114042">AFA KHAN</a>
          <div>BARAN ÇETİN / 57 kg</div>
          <div>15.12.2026</div>
          <div>0.49.50 800m</div>
          <div>İzmir / Kum / Galop / Normal / İç / Rahat</div>
          <div>800: 0.49.50 / 400: 0.24.30</div>
        </div>
        """
        records = parse_galop_page(
            html, "https://www.pegadrom.com/galoplar/2026-12-17/izmir/1-kosu")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["total_time"], "0.49.50")
        self.assertEqual(records[0]["distance_m"], 800)
        self.assertEqual(records[0]["venue_and_track"], "İzmir")
        self.assertEqual(records[0]["surface"], "Kum")
        self.assertEqual(records[0]["workout_type"], "Galop")
        self.assertEqual(records[0]["track_condition"], "Normal")
        self.assertEqual(records[0]["inside_outside"], "İç")
        self.assertEqual(records[0]["effort"], "Rahat")
        self.assertEqual(records[0]["split_times"]["400m"], "0.24.30")

    def test_strips_time_and_distance_prefix_from_metadata_row(self):
        html = """
        <div class="horse-card">
          <a href="/at/114042">AFA KHAN</a>
          <div>BARAN ÇETİN / 57 kg</div>
          <div>15.12.2026</div>
          <div>0.49.50 / 800m / İzmir / Kum / Galop / Normal / İç / Rahat</div>
          <div>800: 0.49.50 / 400: 0.24.30</div>
        </div>
        """
        records = parse_galop_page(
            html, "https://www.pegadrom.com/galoplar/2026-12-17/izmir/1-kosu")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["total_time"], "0.49.50")
        self.assertEqual(records[0]["distance_m"], 800)
        self.assertEqual(records[0]["venue_and_track"], "İzmir")
        self.assertEqual(records[0]["surface"], "Kum")
        self.assertEqual(records[0]["workout_type"], "Galop")

    def test_normalizes_combined_surface_and_excludes_split_times_from_total(self):
        html = """
        <div class="horse-card">
          <a href="/at/114042">AFA KHAN</a>
          <div>BARAN ÇETİN / 57 kg</div>
          <div>15.12.2026</div>
          <div>0.49.50 800m</div>
          <div>İstanbul / Kum - İç / Galop / Normal / Rahat</div>
          <div>800: 0.49.50 / 400: 0.24.30</div>
        </div>
        """
        records = parse_galop_page(
            html, "https://www.pegadrom.com/galoplar/2026-12-17/istanbul/1-kosu")
        self.assertEqual(records[0]["total_time"], "0.49.50")
        self.assertEqual(records[0]["distance_m"], 800)
        self.assertEqual(records[0]["venue_and_track"], "İstanbul")
        self.assertEqual(records[0]["surface"], "Kum")
        self.assertEqual(records[0]["inside_outside"], "Kum - İç" if False else "Kum - İç")

    def test_daily_galop_archive_deduplicates_same_workout_across_races(self):
        record = {"horse_profile_url": "https://www.pegadrom.com/at/111631",
                  "workout_date": "2026-12-10", "total_time": "0.22.20",
                  "distance_m": 400, "venue_and_track": "İstanbul",
                  "surface": "Sentetik", "workout_type": "Sprint", "effort": "Rahat"}
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "galops.jsonl")
            self.assertEqual(append_galop_records([record], path), 1)
            self.assertEqual(append_galop_records([record], path), 0)

    def test_profile_and_workout_archives_deduplicate(self):
        profile = {
            "source_url": "https://www.pegadrom.com/at/111631",
            "horse_name": "BİR KARA VEDAT",
            "snapshot_date": "2026-12-17",
            "tables": [{"kind": "workouts", "headers": ["Tarih", "600m"],
                        "rows": [{"Tarih": "19.11.2026", "600m": "0.38.20"}]}],
        }
        with tempfile.TemporaryDirectory() as directory:
            profile_path = str(Path(directory) / "horses.jsonl")
            workout_path = str(Path(directory) / "workouts.jsonl")
            self.assertEqual(append_profiles([profile], profile_path), 1)
            self.assertEqual(append_profiles([profile], profile_path), 0)
            self.assertEqual(append_workout_rows([profile], workout_path), 1)
            self.assertEqual(append_workout_rows([profile], workout_path), 0)
            saved = json.loads(Path(workout_path).read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(saved["workout"]["600m"], "0.38.20")


if __name__ == "__main__":
    unittest.main()
