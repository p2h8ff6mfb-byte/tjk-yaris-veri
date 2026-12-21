import unittest

try:
    import pandas as pd
    from sistem.bugun import market, program_date
    from sistem.olcum import ozet
except ImportError as exc:          # quality workflow installs no pandas/scikit-learn
    raise unittest.SkipTest(f"sistem dependencies missing: {exc}")


class SistemTests(unittest.TestCase):
    def test_program_date(self):
        self.assertEqual(program_date("x\n20 Aralık 2026\ny"), "2026-12-20")
        self.assertIsNone(program_date("tarih yok"))

    def test_market_uses_agf_far_from_post_and_ganyan_near_post(self):
        g = pd.DataFrame({"agf": [60.0, 40.0], "ganyan_canli": [1.5, 3.0], "dakika": [200.0, 200.0]})
        self.assertAlmostEqual(market(g).iloc[0], 0.6)
        g["dakika"] = 30.0
        m = market(g)
        self.assertAlmostEqual(m.iloc[0], (1 / 1.5) / (1 / 1.5 + 1 / 3.0))

    def test_market_counts_equal_agf_pair_once(self):
        g = pd.DataFrame({"agf": [20.0, 20.0, 60.0], "ganyan_canli": [None] * 3, "dakika": [300.0] * 3})
        m = market(g)
        self.assertAlmostEqual(m.iloc[2], 60 / 80)

    def test_ozet_empty(self):
        self.assertIn("Henüz", ozet("/nonexistent/olcum.jsonl"))


if __name__ == "__main__":
    unittest.main()
