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

    def test_market_is_agf_share(self):
        g = pd.DataFrame({"agf": [60.0, 40.0], "ganyan_canli": [1.5, 3.0], "dakika": [200.0, 200.0]})
        self.assertAlmostEqual(market(g).iloc[0], 0.6)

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

    def test_sabit_oran(self):
        import pandas as pd
        from sistem import sabit
        t = pd.DataFrame({"tarih": "2026-12-26", "hip": "adana", "kosu": 1.0, "no": [1.0, 2.0], "saat": "14:00", "dakika": 90.0})
        P = pd.DataFrame({"tarih": "2026-12-26", "hip": "adana", "kosu": 1, "no": [1, 2, 1, 1], "t": [700, 700, 830, 845], "oran": [2.0, 3.0, 4.0, 9.0]})
        t["sabit"] = sabit.ekle(t, P)
        self.assertEqual(list(t.sabit), [4.0, 3.0])          # koşu saatinden sonraki oran kullanılmaz
        yok = pd.Series([float("nan")] * 2)
        v = sabit.birlestir(t, yok)
        self.assertAlmostEqual(v.sum(), 1)
        self.assertGreater(v[1], v[0])
        self.assertGreater(sabit.birlestir(t, pd.Series([.9, .1]))[0], v[0])      # AGF de pay alır
        self.assertIsNone(sabit.birlestir(t.assign(sabit=[1.0, 3.0]), yok))       # açılmamış oran 1.0 yazılıyor
        self.assertIsNone(sabit.birlestir(t.assign(dakika=600), yok))
        self.assertTrue(sabit.ekle(t, P.iloc[:0]).isna().all())
        self.assertEqual(len(sabit.oku("/yok", ["2026-12-26"])), 0)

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

    def test_ag_puani(self):
        import numpy as np
        import pandas as pd
        from sistem.ozellik_ag import ag_ozellik
        # 6 at 40 gün aynı sahada: A hep önce; KG yalnız B'ye yarıyor
        rng, S = np.random.default_rng(1), []
        for g in range(40):
            kg = g % 2 == 0
            p = {"A": 2., "B": 1.5 if kg else -1.5, "C": .5, "D": 0., "E": -.5, "F": -1.}
            o = sorted(p, key=lambda k: -(p[k] + rng.normal(0, .3)))
            S += [dict(at=k, rid=str(g), gun=100 + 5 * g, order=o.index(k) + 1., derece=80. + o.index(k) * .4, dist=1200., pist="Kum", jok="J" + k, ant="T", baba="S",
                       anne="M", kilo=56., eq="KG" if kg and k == "B" else "") for k in p]
        A = pd.DataFrame(S)
        F = ag_ozellik(A)
        s = A.gun == A.gun.max()
        self.assertEqual(A[s].loc[F.rs_at[s].idxmax(), "at"], "A")
        b = F.rs_tak[(A["at"] == "B") & (A.gun > 250)]
        self.assertGreater(b[A["eq"] == "KG"].min(), b[A["eq"] == ""].max())
        # sonucu değişen gün kendi satırını etkilemez; kısa yol aynı sonucu verir
        A2 = A.copy()
        A2.loc[s, "order"], A2.loc[s, "derece"] = np.nan, np.nan
        son = ag_ozellik(A2, son=int(A.gun.max()))
        self.assertTrue(np.allclose(son.rs_top[s], ag_ozellik(A, son=int(A.gun.max())).rs_top[s]))
        self.assertTrue(son.rs_top[~s].isna().all())

    def test_kilo_taki_notlari(self):
        import pandas as pd
        from sistem.kilo_taki import kilo_notu, kilo_sn, saglamlik, taki_gecmisi, taki_notu
        h = pd.DataFrame(dict(kilo=[54., 54, 54, 60], order=[1, 1, 5, 8]))
        ks = kilo_sn(h, 60., 1400)
        i, m = kilo_notu(h, 60., *ks, 0.)
        self.assertEqual(i, -1)
        self.assertIn("4,5 kg fazla, rakiplerine göre yaklaşık 0,51 sn kayıp; bu kilo ve üstünde 0/1, diğerlerinde 2/3", m)
        i, m = kilo_notu(h, 60., *ks, ks[1])
        self.assertEqual(i, 0)
        self.assertIn("rakipleri de benzer", m)
        self.assertEqual(kilo_notu(h, 50., *kilo_sn(h, 50., 1400), 0.)[0], 1)
        self.assertIsNone(kilo_notu(h, 56., *kilo_sn(h, 56., 1400), 0.))
        self.assertIsNone(kilo_sn(h.head(2), 60., 1400))
        t = pd.DataFrame(dict(eq=["KG SK"] * 5 + ["SK"] * 5, order=[1, 2, 3, 6, 3, 5, 9, 1, 8, 7], _rs=[.4, .3, .2, .1, .2, -.2, -.4, .3, -.3, -.3]))
        self.assertEqual(taki_gecmisi(t, ["KG", "SK"], ["KG"], []), [("KG", "+", "4/5", "1/5", 1, "yarıyor"), ("SK", "", "5/10", "–", 0, "hep takılı"),
                                                                     ("Birlikte", "", "4/5", "1/5", 1, "yarıyor")])
        self.assertEqual(taki_gecmisi(t, ["DB"], ["DB"], ["KG", "SK"]), [("DB", "+", "–", "5/10", 0, "ilk kez"), ("KG", "-", "4/5", "1/5", -1, "yarıyordu"),
                                                                         ("SK", "-", "5/10", "–", 0, "ilk kez takısız")])
        self.assertEqual(taki_gecmisi(t.iloc[:0], ["DB"], [], []), [("DB", "", "–", "–", 0, "ilk koşusu")])
        self.assertEqual(taki_notu(.8, [], ["KG"])[0], 1)
        self.assertEqual(taki_notu(.2, ["DB"], [])[0], -1)
        self.assertIsNone(taki_notu(.8, ["DB"], []))
        self.assertIsNone(taki_notu(float("nan"), ["DB"], []))
        self.assertEqual(saglamlik({"Zemin + mesafe uyumu": 70, "Hız / derece": 66, "Antrenör": 90}), 2)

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

    def test_surpriz_duzeltmesi(self):
        import numpy as np
        import pandas as pd
        from sistem.ozellik_hiz import kilo_farki
        from sistem.surpriz import KATSAYI, duzelt, gunun_surprizleri
        g = pd.DataFrame(dict(pm=[.5, .3, .1, .05, .05]) | {c: [1., 1, 1, 1, 1] for c in KATSAYI})
        qb = np.array([.5, .3, .1, .05, .05])
        self.assertTrue(np.allclose(duzelt(g, qb), qb, atol=.01))      # bilgi eşitse yüzdeler yerinde kalır
        q = duzelt(g.assign(gl_omur=[1, 1, 1, 9, 1]), qb)
        self.assertAlmostEqual(q.sum(), 1)
        self.assertGreater(q[3], q[4])
        self.assertLess(abs(q[0] - .5), .01)
        A = pd.DataFrame(dict(at=["A"] * 3, gun=[1, 5, 9], kilo=[60., 50., 57.], _rs=[.5, .5, np.nan]))
        self.assertEqual(kilo_farki(A)[2], 2)
        d = pd.DataFrame(dict(rid=["a"] * 6 + ["b"] * 6, tarih="2026-12-27", pm=[.4, .2, .15, .1, .08, .07] * 2, qb=[.3, .2, .1, .1, .12, .08, .3, .2, .1, .1, .09, .2]))
        self.assertEqual(gunun_surprizleri(d).tolist(), [0, 0, 0, 0, 2, 0, 0, 0, 0, 0, 0, 1])
        self.assertEqual(gunun_surprizleri(d.assign(qb=np.nan, pm=np.nan)).sum(), 0)

    def test_gunduz_egitim_yok(self):
        import pickle
        import tempfile
        import pandas as pd
        from sistem.calistir import makine_al
        h = pd.DataFrame(dict(tarih=["2026-12-25"], order=[1.], ganyan=[2.]))
        with tempfile.NamedTemporaryFile() as f:
            _, imza = makine_al(f.name, h, 12)
            pickle.dump((imza, "model"), open(f.name, "wb"))
            yeni = pd.concat([h, h])
            self.assertEqual(makine_al(f.name, h, 3)[0], "model")
            self.assertEqual(makine_al(f.name, yeni, 13)[0], "model")       # gündüz: eski model
            self.assertIsNone(makine_al(f.name, yeni, 23)[0])               # gece: eğitim
            pickle.dump((("başka kod",) + imza[1:], "model"), open(f.name, "wb"))
            self.assertIsNone(makine_al(f.name, h, 13)[0])

    def test_sinir_agi(self):
        try:
            import jax  # noqa: F401
        except ImportError:
            self.skipTest("jax yok")
        import numpy as np
        import pandas as pd
        from sistem.sinir import SinirAgi
        rng = np.random.default_rng(0)
        d = pd.DataFrame(dict(rid=np.repeat(np.arange(300), 6), a=rng.normal(size=1800), b=rng.normal(size=1800)))
        d.loc[::17, "b"] = np.nan
        d["order"] = (-(d.a + rng.normal(size=1800) * .3)).groupby(d.rid).rank()
        from sistem.dizi import N, SUTUN
        J = rng.normal(size=(1800, len(SUTUN))).astype("float16")
        J[rng.random(1800) < .3] = np.nan                         # hiç koşmamış at
        J[:, 5 * N:] = np.nan                                      # en çok 5 eski koşu
        d = pd.concat([d, pd.DataFrame(J, columns=SUTUN)], axis=1)
        n = SinirAgi(["a", "b"], tohumlar=(0,), tur=60).fit(d[d.rid < 250])
        t = d[d.rid >= 250]
        u = pd.Series(n.puan(t), index=t.index)
        self.assertGreater((t.a.groupby(t.rid).idxmax() == u.groupby(t.rid).idxmax()).mean(), .7)
        k = t.sample(frac=1, random_state=1)                       # satır sırası puanı değiştirmez
        self.assertTrue(np.allclose(pd.Series(n.puan(k), index=k.index).reindex(t.index), u, atol=1e-4))

    def test_dizi_yalniz_eski_kosular(self):
        import numpy as np
        import pandas as pd
        from sistem.dizi import N, jetonlar
        r = []
        for g in range(4):
            for i, a in enumerate("ABCDE"):
                r.append(dict(rid=f"r{g}", at=a, gun=g * 10, order=(i + g) % 5 + 1, derece=90. + (i + g) % 5, ganyan=2. + i, elo=0., hiz=i, hp=50, kilo=56,
                              kilo_r=0, v_erken=np.nan, v_gec=np.nan, v_kaz=np.nan, st_r=.5, maiden=0, handikap=1, neq=1, pist="Kum", jok="J", hip="x", eq="KG", dist=1400.))
        A = pd.DataFrame(r)
        J = jetonlar(A)
        self.assertTrue(J.iloc[:5].isna().all().all())            # ilk koşuda geçmiş yok
        self.assertEqual(J.loc[15:, [f"z{j}_0" for j in range(4)]].notna().sum(axis=1).tolist(), [3] * 5)
        self.assertEqual(J.loc[15, "z0_3"], 0)
        self.assertEqual(J.loc[17, "z0_3"], float(A.order[12] == 1))
        A2 = A.copy(); A2.loc[15:, ["order", "ganyan", "derece"]] = np.nan      # bugünün sonucu tahmini değiştirmez
        self.assertTrue(np.allclose(J.iloc[15:, :4 * N], jetonlar(A2).iloc[15:, :4 * N], equal_nan=True))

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

    def test_apranti_notlari(self):
        import pandas as pd
        from sistem.apranti import apranti_notlari
        tb = {"son": "2026-12-01", "binici": {
            "A": dict(adlar=["A.A"], sinir=150, toplam=138, yaklasik=True), "B": dict(adlar=["B.B"], sinir=150, toplam=120, yaklasik=True),
            "C": dict(adlar=["C.C"], sinir=150, mezun="2026-11-20", binis=47, galibiyet=3), "D": dict(adlar=["D.D"], sinir=150, toplam=149, yaklasik=True)}}
        gec = pd.DataFrame([("2026-12-05", "A.A", 1., True), ("2026-12-05", "C.C", 1., False), ("2026-12-05", "D.D", 1., True),
                            ("2026-12-06", "D.D", 4., False), ("2026-12-07", "D.D", 1., False)], columns=["tarih", "jok", "order", "apr"])
        d = pd.DataFrame([("2026-12-10", s, j, a) for s, j, a in [("14:00", "A.A", True), ("14:00", "B.B", True), ("14:00", "C.C", False),
                          ("14:30", "C.C", False), ("15:00", "C.C", False), ("14:00", "D.D", False), ("14:00", "X", False)]], columns=["tarih", "saat", "jok", "apr"])
        r = apranti_notlari(d, gec, tb).tolist()
        self.assertIn("yaklaşık 11 galibiyet", r[0])
        self.assertEqual((r[1], r[4], r[6]), ("", "", ""))
        from sistem.apranti import ad_yaz
        self.assertEqual([ad_yaz(x) for x in d.itertuples()][1:3], ["AP B.B", "C.C"])
        self.assertIn("49. koşusu, önceki 48 koşuda 4 galibiyet", r[2])
        self.assertIn("50. koşusu", r[3])
        self.assertIn("(06.12): jokey olarak 2. koşusu, önceki 1 koşuda 1", r[5])

    def test_derece_ozellik_yalniz_gecmisi_gorur(self):
        import numpy as np
        import pandas as pd
        from sistem.ozellik_hiz import derece_ozellik
        A = pd.DataFrame({"at": ["X"] * 4, "gun": [1, 10, 20, 30], "hip": "a", "pist": ["Kum", "Çim", "Kum", "Kum"], "dist": 1400., "derece": [90., 91., 89., np.nan],
                          "hiz": [1., -1., 3., np.nan], "order": [2., 5., 1., np.nan], "rid": list("abcd"), "hp": 50., "sinif": 1., "_rs": [.1, -.2, .3, np.nan]})
        r = derece_ozellik(A)
        self.assertTrue(np.isnan(r.hz_omur[0]))
        self.assertAlmostEqual(r.hz_omur[3], 1.0)
        self.assertAlmostEqual(r.hz_pist_ort[3], 2.0)
        self.assertEqual(r.hz_pist_en[1:].tolist()[1], 1.0)
        B = A.copy(); B.loc[3, ["hiz", "order", "derece", "_rs"]] = [9., 1., 80., 1.]
        pd.testing.assert_series_equal(derece_ozellik(B).loc[3], r.loc[3])       # bugünün sonucu bugünü etkilemez

    def test_eski_sonuc_okuma(self):
        import csv, gzip
        from sistem.eski import oku
        with tempfile.TemporaryDirectory() as t:
            with gzip.open(t + "/2022-07.csv.gz", "wt", encoding="utf-8", newline="") as f:
                csv.writer(f).writerows(["tarih hip kosu saat baslik hava sira at st jokey sahip_ant hnd ganyan agf derece fark".split(),
                    ["2022-07-10", "izmir", "2", "14:30", "ANAVARZA|G 3|₺2.677|4+A|1300 Kum - Normal|₺2.677|1300 Kum - Normal|Sonuçlandı|ANAVARZA|G 3|4+A", "", "1",
                     "(|8|)|TATLIÇAĞ|5y a k|KG|K|DB|ALTAHA|/|TÜKENMEZ|E.KADİRLER", "ST|2", "5y a k|KG|K|DB|E.KADİRLER|51|Kg|+1|(AP)|(AP)|51|Kg|+1", "D.BURAN|/|R.COŞKUN", "Hnd.|42", "Ganyan|-", "AGF|%|14.96|(|3|)", "Derece|1.24.16", "Fark|BY"]])
            r = oku(t).iloc[0]
        self.assertEqual((r["at"], r.no, r["eq"], r.baba, r.anne, r.jok, r.apr, r.kilo), ("TATLIÇAĞ", 8, "KG K DB", "ALTAHA", "TÜKENMEZ", "E.KADİRLER", True, 51.0))
        self.assertEqual((r.dist, r.pist, r.grp, r.tip, r.derece, r.agf, r.ant), (1300.0, "Kum", "4 ve Yukarı Araplar", "ANAVARZA G 3", 84.16, 14.96, "R.COŞKUN"))

    def test_birlesik_toplam_ve_sira(self):
        import numpy as np
        import pandas as pd
        from sistem import model as M
        d = pd.DataFrame({"rid": ["a"] * 3 + ["b"] * 2, "n_kosu": [0, 4, 5, 0, 0], "xg": [.5, 0, -.5, 1., -1.], "ry": [0., .1, -.1, 0., 0.]})
        q = M.birlesik(d, np.log([.5, .3, .2, .6, .4]), (np.array([.7, .4, .5, -.4, .3]), np.array([1.07, -.46])))
        self.assertAlmostEqual(q[:3].sum(), 1.0)
        self.assertAlmostEqual(q[3:].sum(), 1.0)
        self.assertTrue(q[0] > q[1] > q[2] and q[3] > q[4])
        e = d.assign(agf=[40., 40., 20., 10., np.nan], ekuri=[1., 1., 0., 0., 0.], at=list("vwxyz"))
        la = M.agf_log(e)
        self.assertAlmostEqual(float(np.exp(la[:3]).sum()), 1.0)
        self.assertAlmostEqual(la[0], la[1])
        self.assertTrue(la[3:].isna().all())         # AGF'si eksik koşu kullanılmaz

    def test_kac_at_ve_dusen_etiket(self):
        import numpy as np
        import pandas as pd
        from sistem.calistir import dusen_etiketler
        from sistem.kupon import kac_at
        g = pd.DataFrame(dict(no=[1, 2, 3, 4], q=[.1, .5, .3, .1], qb=[np.nan] * 4))
        n, p = kac_at(g)
        self.assertEqual(n, [2, 3])
        self.assertAlmostEqual(p, .8)
        self.assertEqual(kac_at(g.assign(qb=[.4, .1, .1, .4]))[0], [1, 4])
        eski = {"izmir": {"3": {"atlar": [{"no": 9, "etiket": "SÜRPRİZ"}, {"no": 2, "etiket": "DEĞER", "onceki": ["BOMBA", "GİZLİ"]}]}}}
        d = pd.DataFrame(dict(hip="izmir", kosu=3, no=[9, 2, 5], etiket=["", "DEĞER", ""]))
        self.assertEqual(dusen_etiketler(eski, d), [["SÜRPRİZ"], ["BOMBA"], []])

    def test_bos_gunler_doldurulur(self):
        import os
        import tempfile
        import pandas as pd
        from sistem.eski import bosluk_doldur
        A = pd.DataFrame({"tarih": ["2026-09-30", "2026-10-22"], "hip": "izmir", "kosu": 1, "at": ["X (USA)", "Y"], "no": 1, "order": 1.0, "ganyan": 2.0, "derece": 80.0, "kilo": 56.0, "hp": 40.0,
                          "kgs": 9.0, "start": 1.0, "dist": 1200.0, "agf": 30.0, "baba": "B (GB)", "eq": "KG", "ant": "Z", "sahip": "S", "jok": "J", "yas": "3y d e", "ekuri": 0.0})
        k = {"tarih": ["2026-10-05", "2026-10-22"], "kosu": 1, "no": 1}
        with tempfile.TemporaryDirectory() as t:
            for d in ("data/temiz", "data/program", "g"):
                os.makedirs(f"{t}/{d}")
            pd.DataFrame({**k, "hipodrom": "izmir", "sira": 3, "jokey": "J", "apranti": False, "kilo": 57, "derece_sn": 81.0, "kosmadi": False, "ganyan": 4.0, "hnd": 0}).to_csv(f"{t}/data/temiz/2026-10.csv.gz", index=False)
            pd.DataFrame({**k, "hipodrom": "izmir", "yas_ham": "3y d e", "baba": "B", "sahip": "S", "antrenor": "Z", "st": 2, "kgs": 11}).to_csv(f"{t}/data/program/2026-10.csv.gz", index=False)
            pd.DataFrame({**k, "hip": "izmir", "at": "X", "dist": 1400, "pist": "Kum", "grp": "3", "tip": "Maiden", "eq": "SK", "anne": "A", "agf": 12.0}).to_csv(f"{t}/g/ek-2026-10.csv.gz", index=False)
            R = bosluk_doldur(A, t, f"{t}/g")
        self.assertEqual(R.tarih.tolist(), ["2026-09-30", "2026-10-05", "2026-10-22"])       # var olan güne dokunulmaz, tarih sırası korunur
        self.assertEqual((R["at"][1], R.order[1], R["eq"][1], R.dist[1]), ("X (USA)", 3, "SK", 1400))
        self.assertTrue(pd.isna(R.hp[1]))

    def test_firsat(self):
        import json
        import os
        import tempfile
        import pandas as pd
        from sistem.firsat import firsat_olc, firsat_ozet, uygula
        d = pd.DataFrame(dict(hip="izmir", kosu=1, no=[1, 2, 3, 4], qb=[.40, .20, .05, .35], sabit=[2.5, 6.0, 40.0, 3.2], sabitli=True, dakika=200.0))
        r = uygula(d, {}, "11:15")
        self.assertEqual([bool(x) for x in r], [False, True, False, True])        # 1: 1,00 · 3: şans %10'un altında
        eski = {"izmir": {"1": {"atlar": [{"no": 2, "firsat": r[1]}]}}}
        y = uygula(d.assign(sabit=2.0), eski, "13:00")
        self.assertEqual((y[1]["oran"], y[1]["saat"], y[3]), (6.0, "11:15", None))        # ilk oran korunur
        self.assertEqual((y[1]["ilk_pay"], y[1]["son_pay"]), (r[1]["ilk_pay"], .25))        # piyasa payı izlenir
        self.assertEqual(uygula(d.assign(dakika=-5.0), {}, "18:00"), [None] * 4)
        self.assertEqual(uygula(d.assign(sabitli=False), {}, "09:00"), [None] * 4)
        with tempfile.TemporaryDirectory() as k:
            os.makedirs(k + "/t")
            json.dump({"2026-12-30": {"izmir": {"1": {"atlar": [{"no": n, "at": "A", **({"firsat": f} if f else {})} for n, f in zip(d.no, r)]}}}}, open(k + "/t/2026-12-30.json", "w"))
            biten = {("2026-12-30", "izmir"): pd.DataFrame(dict(kosu=[1, 1, 1], no=[1, 2, 3], order=[2.0, 1.0, 3.0]))}      # 4 koşmadı: sayılmaz
            firsat_olc(k + "/t", biten, k + "/o.jsonl")
            y = [json.loads(q) for q in open(k + "/o.jsonl", encoding="utf-8")]
            self.assertEqual([(q["no"], q["donus"]) for q in y], [(2, 6.0)])
            self.assertIn("1 attan 1 tanesi tuttu", firsat_ozet(k + "/o.jsonl"))

    def test_saglam_firsat(self):
        import json
        import os
        import tempfile
        import pandas as pd
        from sistem.firsat import firsat_olc, firsat_ozet, yer_sanslari, yer_uygula
        p = [.40, .25, .15, .10, .06, .04]
        a, b = yer_sanslari(p)
        self.assertAlmostEqual(a.sum(), 3, places=6)
        self.assertAlmostEqual(b.sum(), 4, places=6)
        self.assertTrue(all(x <= y for x, y in zip(a, b)) and list(a) == sorted(a, reverse=True))
        d = pd.DataFrame(dict(hip="izmir", kosu=1, no=range(1, 7), qb=p, sabitli=True, dakika=200.0, o3=[1.01, 1.1, 2.5, 2.0, 9.0, 9.0], o4=[1.01, 1.05, 1.3, 1.4, 1.5, 1.5]), index=range(10, 16))
        r = yer_uygula(d, {}, "11:15")
        self.assertEqual([x and x["tur"] for x in r], [None, None, 3, None, None, None])       # 5 ve 6: ilk 3 şansı %35'in altında
        eski = {"izmir": {"1": {"atlar": [{"no": 3, "yer": r[2]}]}}}
        self.assertEqual(yer_uygula(d.assign(o3=1.5), eski, "13:00")[2]["saat"], "11:15")
        self.assertEqual(yer_uygula(d.assign(dakika=1.0), {}, "13:00"), [None] * 6)
        with tempfile.TemporaryDirectory() as k:
            os.makedirs(k + "/t")
            json.dump({"2026-12-30": {"izmir": {"1": {"atlar": [{"no": 3, "at": "A", "yer": r[2]}]}}}}, open(k + "/t/2026-12-30.json", "w"))
            firsat_olc(k + "/t", {("2026-12-30", "izmir"): pd.DataFrame(dict(kosu=1, no=[1, 2, 3], order=[1.0, 2.0, 3.0]))}, k + "/o.jsonl")
            self.assertEqual(json.loads(open(k + "/o.jsonl", encoding="utf-8").read())["donus"], 2.5)
            self.assertIn("SAĞLAM FIRSAT", firsat_ozet(k + "/o.jsonl"))

    def test_anlatim(self):
        import pandas as pd
        from sistem.anlatim import at_durumu, coz, duzelt
        c = "start verildi 3 numaralı Ala önde ikinci iki numaralı Bala üçüncü 11 numaralı Cila "
        v = coz([[0, 10, c], [10, 20, c], [20, 30, c], [30, 40, "on iki numaralı Dila geride "], [40, 50, c], [50, 60, "2 numaralı Bala kazanıyor "]])
        self.assertEqual([x[3] for x in v if x[0] == "e"][:3], [3, 2, 11])
        self.assertEqual(coz([[0, 1, "x"]]), [])
        h = pd.DataFrame(dict(tarih="2026-01-01", hip="izmir", kosu=1, no=[2, 3, 11, 12], rid="r", at=["B", "A", "C", "D"], order=[1.0, 4.0, 2.0, 3.0]))
        D = at_durumu(h, {("2026-01-01", "izmir", 1): v}, "2026-01-02")
        self.assertTrue(D.an_kayip["A"] < 0 < D.an_kayip["B"])          # A önde gidip sona kaldı
        g = pd.DataFrame(dict(rid=["x", "x", "x"], at=["A", "B", "YENİ"]))
        p = duzelt(g, pd.Series([.4, .4, .2]), D)
        self.assertAlmostEqual(p.sum(), 1)
        self.assertTrue(p[0] > p[1])
        self.assertTrue(duzelt(g, pd.Series([float("nan")] * 3), D).isna().all())
        self.assertTrue(at_durumu(h, {("2026-01-01", "izmir", 1): v}, "2026-01-01").empty)

    def test_kurul(self):
        import os
        import pickle
        import tempfile
        import pandas as pd
        from sistem.bugun import kurul_oyu
        from sistem.calistir import kurul_al, kurula_ekle
        rid = pd.Series(["a", "a", "b", "b"])
        p = kurul_oyu([pd.Series([.5, .5, .9, .1]), pd.Series([.8, .2, .9, .1])], rid)
        self.assertAlmostEqual(p[0] / p[1], 2.0)
        self.assertAlmostEqual(p[2], .9)
        bos = pd.Series([float("nan")] * 4)
        self.assertTrue(kurul_oyu([bos, bos], rid).isna().all())
        with tempfile.TemporaryDirectory() as k:
            y = os.path.join(k, "m.pkl")
            for gun in ("2026-01-01", "2026-01-02", "2026-01-02", "2026-01-03", "2026-01-04"):
                kurula_ekle(y)
                with open(y, "wb") as f:
                    pickle.dump((("kod", 1, gun), "model" + gun[-1]), f)
            self.assertEqual(kurul_al(y, ("kod", 1, "2026-01-04")), ["model2", "model3"])
            self.assertEqual(kurul_al(y, ("yeni", 1, "2026-01-04")), [])

    def test_plase_ikili(self):
        import gzip
        import json
        import os
        import tempfile
        import pandas as pd
        from sistem.bugun import oyunlar
        from sistem.ikili import ilk_uc_ikili, plase_ikili_olc, plase_ikili_ozet, plase_ikilileri
        o = oyunlar("1\n.Koşu\n17:45\n1. ÇİFTE, GANYAN, İKİLİ\n2\n.Koşu\n18:30\n2. ÇİFTE bu koşudan başlar\nGANYAN, PLASE, PLASE İKİLİ bu koşudan başlar")
        self.assertEqual(("PLASE İKİLİ" in o[1], "PLASE İKİLİ" in o[2], "PLASE" in o[2]), (False, True, True))
        T = ilk_uc_ikili([.4, .2, .15, .15, .1])
        self.assertAlmostEqual((T.sum() - T.trace()) / 2, 3, places=6)
        g = pd.DataFrame(dict(no=range(1, 9), qa=[.3, .25, .15, .1, .08, .05, .04, .03], pa=[.12, .12, .16, .3, .15, .06, .05, .04], pikili_var=True))
        r = plase_ikilileri(g)
        self.assertEqual(r[0]["no"], [1, 2])
        self.assertEqual(plase_ikilileri(g.iloc[::-1]), r)
        self.assertEqual(plase_ikilileri(g.assign(pikili_var=None)) + plase_ikilileri(g.assign(pa=float("nan"))), [])
        with tempfile.TemporaryDirectory() as k:
            os.makedirs(k + "/t")
            os.makedirs(k + "/data/odeme")
            json.dump({"2026-12-30": {"izmir": {"1": {"alindi_dk_kala": 20, "plase_ikili": r[:1]}}}}, open(k + "/t/2026-12-30.json", "w"))
            with gzip.open(k + "/data/odeme/2026-12.csv.gz", "wt", encoding="utf-8") as s:
                s.write("tarih,hipodrom,kosu,tur,seq,kombo,tutar\n2026-12-30,izmir,1,PLASE İKİLİ,0,2/1,9.0\n")
            plase_ikili_olc(k + "/t", k, k + "/o.jsonl")
            self.assertIn("1 kombinasyondan 1 tuttu", plase_ikili_ozet(k + "/o.jsonl"))
            self.assertIn("100 TL'ye 450 TL", plase_ikili_ozet(k + "/o.jsonl"))

    def test_ganyan_plase(self):
        import gzip
        import json
        import os
        import tempfile
        import pandas as pd
        from sistem.firsat import gp_olc, gp_ozet, gp_uygula
        d = pd.DataFrame(dict(hip="izmir", kosu=1, no=range(1, 8), qa=[.40, .20, .09, .15, .08, .05, .03], pa=[.40, .10, .02, .11, .17, .1, .1], dakika=60.0))
        r = gp_uygula(d, {}, "13:00")
        self.assertEqual([bool(x) for x in r], [False, True] + [False] * 5)
        self.assertEqual(r[1]["plase"], 1)
        eski = {"izmir": {"1": {"atlar": [{"no": 2, "gp": r[1]}]}}}
        self.assertEqual(gp_uygula(d.assign(dakika=-3.0, qa=.01), eski, "14:05")[1]["saat"], "13:00")
        self.assertIsNone(gp_uygula(d.assign(pa=float("nan")), eski, "13:30")[1])
        with tempfile.TemporaryDirectory() as k:
            os.makedirs(k + "/t")
            os.makedirs(k + "/data/odeme")
            json.dump({"2026-12-30": {"izmir": {"1": {"atlar": [{"no": 2, "at": "A", "gp": r[1]}]}}}}, open(k + "/t/2026-12-30.json", "w"))
            with gzip.open(k + "/data/odeme/2026-12.csv.gz", "wt", encoding="utf-8") as s:
                s.write("tarih,hipodrom,kosu,tur,seq,kombo,tutar\n2026-12-30,izmir,1,GANYAN,0,1,2.5\n2026-12-30,izmir,1,PLASE,0,1,1.2\n2026-12-30,izmir,1,PLASE,1,2,3.4\n")
            biten = {("2026-12-30", "izmir"): pd.DataFrame(dict(kosu=1, no=[1, 2], order=[1.0, 2.0]))}
            gp_olc(k + "/t", k, biten, k + "/o.jsonl")
            y = json.loads(open(k + "/o.jsonl", encoding="utf-8").read())
            self.assertEqual((y["ganyan"], y["plase"]), (0.0, 3.4))
            self.assertIn("plase 1 attan 1 tuttu, 100 TL'ye 340 TL", gp_ozet(k + "/o.jsonl"))

    def test_deger_kuponu(self):
        import gzip
        import json
        import os
        import tempfile
        import pandas as pd
        from sistem.kupon import deger_kuponlari, kupon_olc, kupon_ozet
        x = pd.concat([pd.DataFrame(dict(kosu=k, no=[1, 2, 3, 4], qb=[.4, .3, .2, .1], agf=[60., 10., 25., 5.], dakika=30. * k)) for k in range(1, 8)], ignore_index=True)
        r = deger_kuponlari(x)
        c = [k for k in r if k["tur"] == "ÇİFTE"]
        self.assertEqual(len(c), 6)
        self.assertTrue(all(k["n"] <= 4 and 2 in k["ayak"][0] and k["sans"] >= .2 for k in c))     # 2 no: %30 şans, AGF %10
        self.assertEqual([k["ilk"] for k in r if k["tur"] != "ÇİFTE"], [1, 2])
        self.assertEqual([k["ilk"] for k in deger_kuponlari(x.assign(dakika=x.dakika - 40)) if k["tur"] != "ÇİFTE"], [2])     # başlamış kupon yok
        self.assertTrue(all(k["deger"] > 1 for k in r))
        self.assertEqual(deger_kuponlari(x.assign(agf=x.qb)), [])       # AGF ile aynı düşünüyorsak yalnız kesinti kalır, kupon yazılmaz
        self.assertEqual(deger_kuponlari(x.assign(agf=float("nan"))), [])
        with tempfile.TemporaryDirectory() as k:
            os.makedirs(k + "/data/odeme"); os.makedirs(k + "/t")
            with gzip.open(k + "/data/odeme/2026-12.csv.gz", "wt", encoding="utf-8") as f:
                f.write("tarih,hipodrom,kosu,tur,seq,kombo,tutar\n2026-12-27,izmir,2,ÇİFTE,1,2/4,30.5\n2026-12-27,izmir,3,GANYAN,0,1,2.0\n")
            json.dump({"2026-12-27": {"izmir": {str(i): {"alindi_dk_kala": 5, "kupon": [{"tur": "ÇİFTE", "ayak": [[2, 3], [2, 4]], "n": 4}]} for i in (1, 2)}}}, open(k + "/t/2026-12-27.json", "w"))
            kupon_olc(k + "/t", k, k + "/o.jsonl")
            y = [json.loads(q) for q in open(k + "/o.jsonl", encoding="utf-8")]
            self.assertEqual([(q["bedel"], q["donus"]) for q in y], [(4.0, 30.5), (4.0, 0.0)])
            self.assertIn("2 kuponun 1 tanesi tuttu", kupon_ozet(k + "/o.jsonl"))

    def test_kilo_duzeltmeli_en_iyi_hiz(self):
        import numpy as np
        import pandas as pd
        from sistem.ozellik_hiz import kilo_hiz_en, kosu_ici_sira
        A = pd.DataFrame(dict(at=["A", "A", "A", "B"], gun=[1, 5, 9, 9], kilo=[60., 50., 55., 55.], hiz=[1., 1., 99., 0.], _rs=[.5, .5, .5, .5], rid=["x", "y", "z", "z"]))
        F = kilo_hiz_en(A)
        self.assertTrue(np.isnan(F[0]) and np.isnan(F[3]))
        self.assertAlmostEqual(F[2], 1 + .088 * 5)          # 60 kiloyla koştuğu derece bugünkü 55 kiloda daha değerli; bugünün hızı görülmez
        self.assertEqual(kosu_ici_sira(A, F).tolist()[3], 0)

    def test_idman_satir_ve_birlesim(self):
        import pandas as pd
        from sistem.idman import SUTUN, galop_oku, satir
        w = {"Tarih": "15.11.2026", "Hipodrom": "Bursa", "İdman": "Galop Hafif Çalışarak", "1000": "1.03.50", "800": "·", "600": "·", "400": "26.30", "Pist": "Kum İç", "İdman jokeyi": "AYTEK DÜLGER"}
        x = dict(zip(SUTUN, satir("Puyol", w)))
        self.assertEqual((x["it"], x["at"], x["tur"], x["durum"], x["pist"], x["pdur"], x["p400"], x["p1000"]), ("2026-11-15", "PUYOL", "Galop", "Hafif Çalışarak", "Kum", "İç", 26.3, 63.5))
        self.assertTrue(x["p800"] != x["p800"])
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(t + "/galop")
            pd.DataFrame([["2026-11-15", "Bursa", "PUYOL", 26.3]], columns=["it", "hip", "at", "p400"]).to_csv(t + "/galop/2026-11.csv.gz", index=False)
            pd.DataFrame([x, {**x, "it": "2026-11-20"}, {**x, "it": "2025-01-01"}]).to_csv(t + "/ek.csv.gz", index=False)
            G = galop_oku(t, t + "/ek.csv.gz")
        self.assertEqual(sorted(G["it"]), ["2026-11-15", "2026-11-20"])      # aynı gün ikinci kez eklenmez


if __name__ == "__main__":
    unittest.main()
