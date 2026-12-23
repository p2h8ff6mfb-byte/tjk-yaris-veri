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
        g = pd.DataFrame({"agf": [20.0, 20.0, 60.0], "ganyan_canli": [None] * 3, "dakika": [200.0] * 3})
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

    def test_gallop_rider_matches_race_jockey(self):
        from sistem.ozellik_ek import jokey_eslesir as j
        self.assertTrue(j("MÜS.ÇELİK", "MÜSLÜM ÇELİK"))
        self.assertTrue(j("M.S.ÇELİK", "MEHMET SALİH ÇELİK"))
        self.assertFalse(j("M.S.ÇELİK", "MUSTAFA ÇELİK"))
        self.assertFalse(j("V.ABİŞ", "K. CAN ABİŞ"))

    def test_equipment_effect_uses_own_history(self):
        import pandas as pd
        from sistem.tablo import taki_etkisi
        h = pd.DataFrame(dict(eq=["DB"] * 4 + [""] * 4, order=[1, 1, 2, 3, 7, 8, 9, 6], hiz=[1.] * 4 + [-1.] * 4, _rs=[.3] * 4 + [-.3] * 4))
        self.assertGreater(taki_etkisi(h, ["DB"], [])[0][0], 0)
        self.assertLess(taki_etkisi(h, [], ["DB"])[0][0], 0)
        self.assertIn("DB ile 2/4, onsuz 0/4", taki_etkisi(h, ["DB"], [])[0][1])

    def test_scratched_horse_is_dropped(self):
        from sistem.bugun import program_rows
        t = "6\n.Koşu\n17:00\nMaiden\n₺500.000\n3İ\n1400 Kum - Normal\n"
        r = lambda no, j: dict(race_index=6, no=no, name=f"AT {no}", raw={"Jokey": j}, weight_kg=57.0)
        rec = dict(captured_at="2026-12-22T14:00:00+03:00", visible_text=t, runner_rows=[r(1, "3y d e A.KAYA 57 Kg"), r(2, "2y d e (KOŞMAZ)")])
        self.assertEqual(program_rows(rec, "2026-12-22", "adana").no.tolist(), [1])

    def test_coupon_is_narrow_on_clear_race(self):
        from sistem.kupon import ayaklar
        n = ayaklar([[.8, .1, .1], [.2] * 5], 5)
        self.assertEqual(n, [1, 5])

    def test_value_exacta_needs_market_and_edge(self):
        import pandas as pd
        from sistem.ikili import deger_ikilileri, ikili_olasilik
        self.assertAlmostEqual(ikili_olasilik([.3, .2, .2, .1, .1, .05, .05]).sum() / 2, 1)
        g = pd.DataFrame(dict(no=range(1, 9), pm=[.125] * 8, qb=[.3, .3] + [.4 / 6] * 6))
        self.assertEqual(deger_ikilileri(g)[0]["no"], [1, 2])
        self.assertEqual(deger_ikilileri(g.assign(qb=g.pm)), [])
        self.assertEqual(deger_ikilileri(g.assign(pm=None)), [])

    def test_hidden_horse_flag(self):
        import pandas as pd
        from sistem.tablo import gizli_atlar
        d = pd.DataFrame(dict(msira=[1, 4, 5, 6, 7], psira=[1, 9, 3, 9, 2], q=[.4, .1, .1, .1, .07]))
        P = pd.DataFrame({f"e{i}": [90, 90, 10, 10, 90] for i in range(5)} | {"Galop": [0, 0, 0, 99, 0]})
        self.assertEqual(gizli_atlar(d, P)[0].tolist(), [False, True, True, False, False])
        self.assertFalse(gizli_atlar(d.assign(q=.05), P)[0].any())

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
