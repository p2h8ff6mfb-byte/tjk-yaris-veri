"""FIRSAT: sabit ihtimalli ganyan oranı, bizim verdiğimiz şansa göre fazla yüksek olan atlar (29 Aralık 2026).

Kural: birleşik şans >= %10 ve şans x sabit oran >= 1,10. Etiket ilk çıktığı anda oran ve saatiyle kaydedilir, sonra oran değişse de silinmez.
Ölçüm: model yalnız Eylül sonuna kadar eğitildi, 24 Ekim - 28 Aralık 2026, yarış yarış o anda yayında olan oranla:
  ilk açılan oranlar: 371 at, %20 kazandı, 100 TL'ye 127 TL (%90 aralık 103-153; ilk ay 125, ikinci 128)
  yarışa 1 saat kala : 287 at, 100 TL'ye 102 TL. Yani erken alınan oran önemli.
  aynı kural, modelin olasılıkları koşu içinde karıştırılınca: 82 TL. Favoriye oynamak: 62 TL. Bahis marjı yaklaşık %33.
Sonuç az sayıda kazanana dayanıyor (240 atta en büyük 5 ödeme çıkarılınca 104 TL): canlıda data/firsat-olcum.jsonl ile izlenir.
"""
import json
import os

import numpy as np
import pandas as pd

SANS, DEGER, EN_GEC_DK = .10, 1.10, 5


def uygula(sub, eski: dict, saat: str) -> list:
    """Her at için {oran, saat, sans} ya da None. eski: bugünün daha önce kaydedilmiş listesi."""
    r = []
    pay = (1 / sub.sabit).where(sub.sabit > 1.01) if "sabit" in sub else sub.qb * float("nan")
    pay = pay / pay.groupby([sub.hip, sub.kosu]).transform("sum")
    for x, py in zip(sub.itertuples(), pay):
        k = eski.get(x.hip, {}).get(str(x.kosu), {})
        f = next((a.get("firsat") for a in k.get("atlar", []) if a["no"] == int(x.no)), None)
        if f and x.dakika > 0 and py == py:
            f = {**f, "son_pay": round(float(py), 4)}          # para bu ata geldi mi: ilk ve son piyasa payı
        if not f and getattr(x, "sabitli", False) and x.qb == x.qb and x.dakika > EN_GEC_DK and x.qb >= SANS and x.qb * x.sabit >= DEGER:
            f = {"oran": round(float(x.sabit), 2), "saat": saat, "sans": round(float(x.qb), 4), "dk": round(float(x.dakika)), "ilk_pay": round(float(py), 4), "son_pay": round(float(py), 4)}
        r.append(f or None)
    return r


# Sağlam fırsat: sabit ihtimalli "İlk 3" (1100) ve "İlk 4" (1101). Aynı ölçüm dönemi, şans >= %35 ve değer >= 1,05, at başına en iyisi:
# ilk oranlarla 262 at, %51 tuttu, 100 TL'ye 114 TL (%90 aralık 104-124); 2 saat, 1 saat, 30 ve 5 dakika kala 109, 109, 111, 107. Sahte modelle 72-76.
US, YER_SANS, YER_DEGER = (1.0, .79, .66, .57), .35, 1.05        # 2., 3., 4. sıra üsleri Eylül 2026 öncesi koşulardan


def yer_sanslari(p, n=20000):
    """Kazanma şanslarından ilk 3 ve ilk 4 şansları: sıralar tek tek çekilir, arka sıralarda şanslar birbirine yaklaşır."""
    p = np.asarray(p, float)
    lp, rg = np.log(np.maximum(p / p.sum(), 1e-9)), np.random.default_rng(0)
    al = np.zeros((n, len(p)), bool)
    r = {}
    for s in range(1, 5):
        if s <= len(p):
            u = np.where(al, -np.inf, lp * US[s - 1] + rg.gumbel(size=al.shape))
            al[np.arange(n), u.argmax(1)] = True
        r[s] = al.mean(0)
    return r[3], r[4]


def yer_uygula(sub, eski: dict, saat: str) -> list:
    """Her at için {tur, oran, saat, sans, dk} ya da None; ilk çıkan kayıt korunur."""
    r = dict.fromkeys(sub.index)
    for (hip, kosu), g in sub.groupby(["hip", "kosu"]):
        k = {a["no"]: a.get("yer") for a in eski.get(hip, {}).get(str(kosu), {}).get("atlar", [])}
        uygun = "o3" in g and g.sabitli.all() and g.qb.notna().all() and g.dakika.min() > EN_GEC_DK
        s3, s4 = yer_sanslari(g.qb.values) if uygun else (g.qb, g.qb)
        for i, x, a, b in zip(g.index, g.itertuples(), s3, s4):
            r[i] = k.get(int(x.no))
            if r[i] or not uygun:
                continue
            aday = [(q * o, t, o, q) for t, o, q in ((3, x.o3, a), (4, x.o4, b)) if o == o and o > 1.01 and q >= YER_SANS and q * o >= YER_DEGER]
            if aday:
                _, t, o, q = max(aday)
                r[i] = {"tur": t, "oran": round(float(o), 2), "saat": saat, "sans": round(float(q), 4), "dk": round(float(x.dakika))}
    return list(r.values())


# GANYAN-PLASE: TJK'nın kendi ganyan ve plase havuzu, yalnız AGF'ye göre. Kural: şans >= %10 ve şans, AGF payının 1,1/0,72 katından fazla.
# Resmî ödemelerle, her dönem yalnız öncesiyle eğitilen modelle, Ocak 2025 - Aralık 2026: ganyan 4.397 at 100 TL'ye 120 (%90 aralık 113-127),
# plase 2.724 at 131 (122-143; en büyük 10 ödeme çıkınca 119); ikisi de 8 çeyreğin 8'inde 100'ün üstünde. Karıştırılmış model: ganyan 72, plase 84.
# Eylül sonuna kadar eğitilmiş modelle 24 Ekim - 28 Aralık: ganyan 112 (85-138), plase 122 (88-161). AGF'nin 1 saat önceki haliyle sonuç bozulmadı.
GP_SANS, GP_DEGER, GP_PAY, PLASE_AT = .10, 1.10, .72, 7
GP_GUCLU = 1.35         # ★: ganyan 1.368 at, 100 TL'ye 136 (1,10-1,35 arası 113); yalnız işaret, kural değişmez


def gp_uygula(sub, eski: dict, saat: str) -> list:
    """Her at için {sans, agf, saat, dk, plase} ya da None. Her güncellemede yeniden hesaplanır; koşu başlayınca son hali kalır."""
    n = sub.groupby(["hip", "kosu"]).no.transform("size")
    r = []
    for x, k in zip(sub.itertuples(), n):
        if x.dakika <= EN_GEC_DK:
            r.append(next((a.get("gp") for a in eski.get(x.hip, {}).get(str(x.kosu), {}).get("atlar", []) if a["no"] == int(x.no)), None))
        elif x.qa == x.qa and x.pa == x.pa and x.qa >= GP_SANS and x.qa * GP_PAY / x.pa > GP_DEGER:
            r.append({"sans": round(float(x.qa), 4), "agf": round(float(x.pa), 4), "saat": saat, "dk": round(float(x.dakika)), "plase": int(pv if (pv := getattr(x, "plase_var", None)) is not None and pv == pv else k >= PLASE_AT)})
        else:
            r.append(None)
    return r


def odeme_oku(src, aylar):
    """{(tarih, hip, koşu, tür): {at no: resmî ödeme}}; tür GANYAN ya da PLASE."""
    r = {}
    for ay in aylar:
        yol = os.path.join(src, "data", "odeme", f"{ay}.csv.gz")
        if os.path.exists(yol):
            d = pd.read_csv(yol, dtype=str)
            for x in d[d.tur.isin(["GANYAN", "PLASE"])].itertuples():
                for no in str(x.kombo).split("/"):
                    if no.isdigit():
                        r.setdefault((x.tarih, x.hipodrom, int(x.kosu), x.tur), {})[int(no)] = float(x.tutar)
    return r


def gp_olc(tahmin_klasoru, src, biten, cikti):
    dosya = sorted(os.listdir(tahmin_klasoru))
    odeme = odeme_oku(src, sorted({f[:7] for f in dosya if f[:10] >= "2026-12-30"}))
    with open(cikti, "w", encoding="utf-8") as s:
        for f in dosya:
            with open(os.path.join(tahmin_klasoru, f), encoding="utf-8") as g:
                veri = json.load(g)
            for tarih, hipler in veri.items():
                for hip, kosular in hipler.items():
                    d = biten.get((tarih, hip))
                    kosan = set() if d is None else {(int(k), int(n)) for k, n, o in zip(d.kosu, d.no, d.order) if o == o}
                    for k, v in kosular.items():
                        gan, pl = (odeme.get((tarih, hip, int(k), t)) for t in ("GANYAN", "PLASE"))
                        for a in v["atlar"]:
                            if a.get("gp") and gan and (int(k), a["no"]) in kosan:
                                s.write(json.dumps({"tarih": tarih, "hip": hip, "kosu": int(k), "no": a["no"], "at": a["at"], **a["gp"],
                                                    "ganyan": gan.get(a["no"], 0.0), "plase": pl.get(a["no"], 0.0) if pl else None}, ensure_ascii=False) + "\n")


def gp_ozet(yol):
    h = [json.loads(x) for x in open(yol, encoding="utf-8")] if os.path.exists(yol) else []
    m = []
    for ad, r in (("ganyan", [x["ganyan"] for x in h]), ("plase", [x["plase"] for x in h if x["plase"] is not None])):
        if r:
            m.append(f"{ad} {len(r)} attan {sum(x > 0 for x in r)} tuttu, 100 TL'ye {100 * sum(r) / len(r):.0f} TL")
    return "GANYAN-PLASE: " + "; ".join(m) + "." if m else ""


def firsat_olc(tahmin_klasoru, biten, cikti):
    """biten: {(tarih, hip): sonuç satırları (kosu, no, order)}. Her FIRSAT atı bir satır; dönüş = kazandıysa etiketin çıktığı andaki oran."""
    with open(cikti, "w", encoding="utf-8") as s:
        for f in sorted(os.listdir(tahmin_klasoru)):
            with open(os.path.join(tahmin_klasoru, f), encoding="utf-8") as g:
                veri = json.load(g)
            for tarih, hipler in veri.items():
                for hip, kosular in hipler.items():
                    d = biten.get((tarih, hip))
                    if d is None:
                        continue
                    kaz = {(int(k), int(n)) for k, n, o in zip(d.kosu, d.no, d.order) if o == 1}
                    sira = {(int(k), int(n)): o for k, n, o in zip(d.kosu, d.no, d.order) if o == o}
                    kosan, sonuclu = {(int(k), int(n)) for k, n, o in zip(d.kosu, d.no, d.order) if o == o}, {k for k, _ in kaz}
                    for k, v in kosular.items():
                        for a in v["atlar"]:
                            if a.get("yer") and int(k) in sonuclu and (int(k), a["no"]) in kosan:
                                s.write(json.dumps({"tarih": tarih, "hip": hip, "kosu": int(k), "no": a["no"], "at": a["at"], **a["yer"],
                                                    "donus": a["yer"]["oran"] if sira[int(k), a["no"]] <= a["yer"]["tur"] else 0.0}, ensure_ascii=False) + "\n")
                            if a.get("firsat") and int(k) in sonuclu and (int(k), a["no"]) in kosan:
                                s.write(json.dumps({"tarih": tarih, "hip": hip, "kosu": int(k), "no": a["no"], "at": a["at"], **a["firsat"],
                                                    "donus": a["firsat"]["oran"] if (int(k), a["no"]) in kaz else 0.0}, ensure_ascii=False) + "\n")


def firsat_ozet(yol):
    h = [json.loads(x) for x in open(yol, encoding="utf-8")] if os.path.exists(yol) else []
    m = []
    for ad, r in (("FIRSAT (ganyan)", [x for x in h if "tur" not in x]), ("SAĞLAM FIRSAT (İlk 3/İlk 4)", [x for x in h if "tur" in x])):
        if r:
            m.append(f"{ad}: {len(r)} attan {sum(x['donus'] > 0 for x in r)} tanesi tuttu ({sum(x['sans'] for x in r):.1f} bekleniyordu), 100 TL'ye {100 * sum(x['donus'] for x in r) / len(r):.0f} TL döndü.")
    h = [x["son_pay"] / x["ilk_pay"] for x in h if x.get("ilk_pay") and x.get("son_pay")]
    if h:          # geçmişte 371 atta +%9,6 (t 4,7); FIRSAT olmayan atlarda -%2,7. Sonuçtan bağımsız, şansa daha az bağlı ölçü
        m.append(f"FIRSAT atlarının piyasa payı etiketten yarışa ortalama %{100 * (np.exp(np.mean(np.log(h))) - 1):+.1f} değişti.")
    return " ".join(m)
