"""Değer ikilisi: modelin, piyasanın verdiğinden belirgin yüksek şans gördüğü ikili kombinasyonları.

Kural 2025 verisinde seçildi, 2026'da değiştirilmeden sınandı (gerçek ikili ödemeleri, 22 Aralık 2026 ölçümü):
2025 +%21, 2026 +%21, kaynağın günü gününe toplandığı 10 Ekim-21 Aralık döneminde yalnız +%2. Kanıt sayılmaz; her gün ölçülür.
"""
import glob
import itertools
import json
import os

import numpy as np

ORAN, EN_AZ, EN_COK = 1.3, .01, 5        # model/piyasa oranı, en az olasılık, koşu başına en çok kombinasyon


def ikili_olasilik(p):
    """İlk iki sıra (sırasız). İkincilik için olasılıklar yumuşatılır (indirgenmiş Harville)."""
    p = np.asarray(p, float) / np.sum(p)
    a = p ** .85
    t = p[:, None] * a[None, :] / (a.sum() - a)[:, None]
    np.fill_diagonal(t, 0)
    return t + t.T


def deger_ikilileri(g):
    """g: bir koşunun satırları (no, qb, pm). Piyasa yoksa ya da 7'den az at varsa boş (ikili 7+ atlı koşuda oynanır)."""
    if len(g) < 7 or g.qb.isna().any() or g.pm.isna().any():
        return []
    A, B, no = ikili_olasilik(g.qb), ikili_olasilik(g.pm), g.no.astype(int).tolist()
    s = [(A[i, j], A[i, j] / B[i, j], tuple(sorted((no[i], no[j])))) for i, j in itertools.combinations(range(len(g)), 2)]
    s = sorted((x for x in s if x[0] >= EN_AZ and x[1] > ORAN), reverse=True)[:EN_COK]
    return [{"no": list(k), "sans": round(float(a), 4), "oran": round(float(r), 2)} for a, r, k in s]


def ikili_olc(tahmin_klasoru, src, cikti):
    """Yarıştan önce kaydedilmiş ikilileri gerçek ödemelerle karşılaştırır (kombinasyon başına 1 TL)."""
    import pandas as pd
    fs = sorted(glob.glob(os.path.join(src, "data/odeme/*.csv.gz")))[-3:]
    if not fs:
        return
    O = pd.concat([pd.read_csv(f) for f in fs])
    O = O[O.tur == "İKİLİ"]
    ode = {}
    for r in O.itertuples():
        try:
            ode.setdefault((r.tarih, r.hipodrom, str(r.kosu)), {})[tuple(sorted(map(int, str(r.kombo).split("/"))))] = float(str(r.tutar).replace(",", "."))
        except ValueError:
            continue
    satir = []
    for f in sorted(os.listdir(tahmin_klasoru)):
        for tarih, hipler in json.load(open(os.path.join(tahmin_klasoru, f), encoding="utf-8")).items():
            for hip, kosular in hipler.items():
                for k, v in kosular.items():
                    o = ode.get((tarih, hip, k))
                    if v.get("ikili") and o and v.get("alindi_dk_kala", -1) > 0:
                        satir.append({"tarih": tarih, "hip": hip, "kosu": int(k), "bedel": len(v["ikili"]),
                                      "donus": round(sum(o.get(tuple(x["no"]), 0) for x in v["ikili"]), 2)})
    with open(cikti, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in satir)


def ikili_ozet(yol):
    r = [json.loads(x) for x in open(yol, encoding="utf-8")] if os.path.exists(yol) else []
    if not r:
        return "Değer ikilisi: henüz ölçülmüş koşu yok."
    b, d = sum(x["bedel"] for x in r), sum(x["donus"] for x in r)
    return f"Değer ikilisi: {len(r)} koşu, {b} kombinasyon, {sum(x['donus'] > 0 for x in r)} koşuda tuttu, getiri %{100 * (d / b - 1):+.0f}."
