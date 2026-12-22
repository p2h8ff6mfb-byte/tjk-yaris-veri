import unittest

try:
    import pandas as pd
    from sistem.bugun import market, program_date
    from sistem.olcum import degerlendir, ozet
    from sistem.bugun import grup_adi
    from sistem.calistir import birlestir
    import json, os, tempfile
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

    def test_named_race_header(self):
        from sistem.bugun import _BASLIK
        t = "5\n.Koşu\n16:00\nMaiden\n₺500.000\n3İ\n1400 Kum - Normal\n6\n.Koşu\n17:00\nETHEM MENDERES\nG 3\n₺2.677.500\n3+İ\n1600 Kum - Normal\n"
        self.assertEqual([(m[0], m[2], m[3]) for m in _BASLIK.findall(t)], [("5", "Maiden", "3İ"), ("6", "G 3", "3+İ")])

    def test_thin_early_agf_is_ignored(self):
        import pandas as pd
        from sistem.bugun import market
        g = pd.DataFrame(dict(dakika=[400, 400], agf=[60., 40.], ganyan_canli=[None, None]))
        self.assertTrue(market(g).isna().all())
        self.assertAlmostEqual(market(g.assign(dakika=200)).iloc[0], .6)

    def test_grup_adi(self):
        self.assertEqual(grup_adi("4+A"), "4 ve Yukarı Araplar")
        self.assertEqual(grup_adi("3İ"), "3 Yaşlı İngilizler")

    def test_prerace_prediction_survives_later_run(self):
        eski = {"bursa": {"1": {"alindi_dk_kala": 90, "x": "once"}, "2": {"alindi_dk_kala": 100, "x": "once"}}}
        yeni = {"bursa": {"1": {"alindi_dk_kala": -5, "x": "sonra"}, "2": {"alindi_dk_kala": 20, "x": "sonra"}}}
        r = birlestir(eski, yeni)["bursa"]
        self.assertEqual((r["1"]["x"], r["2"]["x"]), ("once", "sonra"))

    def test_only_prerace_predictions_are_measured(self):
        with tempfile.TemporaryDirectory() as t:
            os.mkdir(t + "/tahmin")
            at = [{"no": 5, "piyasa": .2, "birlesik": .3}, {"no": 2, "piyasa": .8, "birlesik": .7}]
            json.dump({"2026-12-01": {"bursa": {"1": {"alindi_dk_kala": 60, "atlar": at}, "2": {"alindi_dk_kala": -60, "atlar": at}}}},
                      open(t + "/tahmin/2026-12-01.json", "w"))
            with open(t + "/s.jsonl", "w") as f:
                f.write(json.dumps({"source_url": "https://x/?tarih=2026-12-01&yer=bursa",
                                    "runner_rows": [{"race_index": k, "finish": 1, "no": 5} for k in (1, 2)]}))
            r = degerlendir(t + "/tahmin", t + "/s.jsonl", t + "/o.jsonl", "2026-12-02")
            self.assertEqual((r[0]["kosu"], r[0]["model_ilk"], r[0]["piyasa_favori"]), (1, 1, 0))


if __name__ == "__main__":
    unittest.main()
