import unittest

from tjk.dashboard_data import flatten_bulletins, flatten_programs


class DashboardDailyDataTests(unittest.TestCase):
    def test_program_entries_are_flattened_with_kilo_jockey_and_draw(self):
        rows = flatten_programs([{
            "source_url": "https://example.test/program",
            "race_date": "2026-12-20",
            "venue_slug": "adana",
            "captured_at": "2026-12-19T18:30:00+03:00",
            "races": [{"race_number": 2, "time": "15:00", "distance_m": 1300,
                       "entries": [{"No": "4", "At": "AKKAYA", "Jokey": "A. Aslan",
                                   "Kilo": "57", "Kulvar": "6", "Takı": "DB"}]}],
        }])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["horse"], "AKKAYA")
        self.assertEqual(rows[0]["jockey"], "A. Aslan")
        self.assertEqual(rows[0]["weight"], "57")
        self.assertEqual(rows[0]["draw"], "6")
        self.assertEqual(rows[0]["equipment"], "DB")

    def test_bulletins_keep_public_ranking_and_gated_races(self):
        rows = flatten_bulletins([{
            "source_url": "https://example.test/y/adana/2026-12-20",
            "race_date": "2026-12-20", "venue_slug": "adana",
            "races": [
                {"race_number": 1, "ranking_top3": [{"rank": 1, "no": 3, "name": "AKKAYA"}]},
                {"race_number": 2, "ranking_top3": [], "gated": True},
            ],
        }])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["ranking_top3"][0]["name"], "AKKAYA")
        self.assertTrue(rows[1]["gated"])


if __name__ == "__main__":
    unittest.main()
