import unittest

from tjk.dashboard_data import aggregate_horse_jockey_stats, aggregate_jockey_stats, flatten_bulletins, flatten_programs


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

    def test_horse_jockey_pair_history_is_counted_separately(self):
        rows = aggregate_horse_jockey_stats([
            {"date": "2026-12-18", "venue": "Adana", "race": 1, "horse": "AT A", "jockey": "A. Aslan", "finish": "1"},
            {"date": "2026-12-18", "venue": "Adana", "race": 1, "horse": "AT A", "jockey": "A. Aslan", "finish": "1"},
            {"date": "2026-12-17", "venue": "İzmir", "race": 3, "horse": "AT A", "jockey": "A. Aslan", "finish": "2"},
            {"date": "2026-12-16", "venue": "İzmir", "race": 4, "horse": "AT A", "jockey": "B. Çetin", "finish": "4"},
        ])
        pair = next(x for x in rows if x["jockey"] == "A. Aslan")
        self.assertEqual(pair["starts"], 2)
        self.assertEqual(pair["wins"], 1)
        self.assertEqual(pair["top3"], 2)
        self.assertEqual(pair["win_pct"], 50.0)

    def test_jockey_stats_count_unique_starts_and_calculate_win_rates(self):
        rows = aggregate_jockey_stats([
            {"date": "2026-12-18", "venue": "Adana", "race": 1, "horse": "AT A", "jockey": "A. Aslan", "finish": "1"},
            {"date": "2026-12-18", "venue": "Adana", "race": 1, "horse": "AT A", "jockey": "A. Aslan", "finish": "1"},
            {"date": "2026-12-17", "venue": "İzmir", "race": 3, "horse": "AT B", "jockey": "A. Aslan", "finish": "3"},
            {"date": "2026-12-16", "venue": "İzmir", "race": 4, "horse": "AT C", "jockey": "A. Aslan", "finish": "5"},
        ])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["starts"], 3)
        self.assertEqual(rows[0]["wins"], 1)
        self.assertEqual(rows[0]["top3"], 2)
        self.assertEqual(rows[0]["win_pct"], 33.3)
        self.assertEqual(rows[0]["top3_pct"], 66.7)



if __name__ == "__main__":
    unittest.main()
