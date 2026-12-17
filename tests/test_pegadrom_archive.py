import json
import tempfile
import unittest
from pathlib import Path

from tjk.pegadrom_archive import (
    append_profiles, append_workout_rows, parse_profile, parse_profile_links,\n    select_profiles_for_refresh,
)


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


    def test_refreshes_only_new_or_stale_profiles(self):
        discovered = {"https://www.pegadrom.com/at/1",
                      "https://www.pegadrom.com/at/2",
                      "https://www.pegadrom.com/at/3"}
        latest = {
            "https://www.pegadrom.com/at/1": "2026-12-17",
            "https://www.pegadrom.com/at/2": "2026-12-01",
        }
        selected = select_profiles_for_refresh(
            discovered, latest, __import__("datetime").date(2026, 12, 17), refresh_days=7)
        self.assertEqual(selected, ["https://www.pegadrom.com/at/2",
                                    "https://www.pegadrom.com/at/3"])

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
