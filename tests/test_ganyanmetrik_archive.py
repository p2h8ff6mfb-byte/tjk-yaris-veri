import json
import tempfile
import unittest
from pathlib import Path

from tjk.ganyanmetrik_archive import append_profiles, parse_profile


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

    def test_rejects_non_profile_url(self):
        with self.assertRaises(ValueError):
            parse_profile("<h1>test</h1>", "https://www.ganyanmetrik.com/")

    def test_archive_deduplicates_by_source_url(self):
        profile = {"source_url": "https://www.ganyanmetrik.com/at/test-horse-123",
                   "horse_name": "TEST HORSE", "tables": []}
        with tempfile.TemporaryDirectory() as directory:
            target = str(Path(directory) / "ganyanmetrik.jsonl")
            self.assertEqual(append_profiles([profile], target), 1)
            self.assertEqual(append_profiles([profile], target), 0)
            saved = [json.loads(x) for x in Path(target).read_text(encoding="utf-8").splitlines()]
            self.assertEqual(len(saved), 1)


if __name__ == "__main__":
    unittest.main()
