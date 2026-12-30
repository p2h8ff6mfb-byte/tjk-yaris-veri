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


# PLASE İKİLİ: iki at da ilk 3'e girerse tutar; tarife 2 TL (en küçük ödeme 2,10), dönüş ona göre hesaplandı. Yalnız AGF ve model, sabit oran yok.
# Kural: şans >= %8 ve şans, AGF'nin verdiği şansın 1,6 katından fazla. Resmî ödemeler, her dönem yalnız öncesiyle eğitilen model:
# Ocak 2025 - Aralık 2026: 6.483 kombinasyon, %15,5 tuttu, 100 TL'ye 148 (%90 aralık 139-156), 8 çeyreğin 8'i 100'ün üstünde; en uzun boş seri 51.
# Eylül sonuna kadar eğitilmiş model, 24 Ekim - 28 Aralık, yarıştan 1 saat önceki AGF: 437 kombinasyon, %13,3, 149 (109-185).
# Yayındaki listelerle 22-29 Aralık: 53 kombinasyonda 6 (7,6 bekleniyordu), 71. Canlıda kanıtlanmadı.
PI_GUCLU = 1.9          # ★: 2.695 kombinasyon, 2025'te 149-199, 2026'da 157-170 (altındakiler 135-138); yalnız işaret
PI_SANS, PI_ORAN, PI_TARIFE, PI_US = .08, 1.6, 2, (1.0, .79, .66)


def ilk_uc_ikili(p, n=20000):
    """[i, j]: i ve j'nin ikisinin de ilk 3'te olma ihtimali."""
    p = np.asarray(p, float)
    lp, rg = np.log(np.maximum(p / p.sum(), 1e-9)), np.random.default_rng(0)
    al = np.zeros((n, len(p)), bool)
    for us in PI_US:
        al[np.arange(n), np.where(al, -np.inf, lp * us + rg.gumbel(size=al.shape)).argmax(1)] = True
    al = al.astype(float)
    return al.T @ al / n


def plase_ikilileri(g):
    """g: bir koşunun satırları (no, qa, pa, pikili_var). Oyun o koşuda açık değilse ya da AGF yoksa boş."""
    if "pikili_var" not in g or not all(v is True or v == 1 for v in g.pikili_var) or len(g) < 4 or g.qa.isna().any() or g.pa.isna().any():
        return []
    g = g.sort_values("no")          # benzetim satır sırasına bağlı; tablo ve kayıt aynı sonucu versin
    A, B, no = ilk_uc_ikili(g.qa), ilk_uc_ikili(g.pa), g.no.astype(int).tolist()
    s = [(A[i, j], A[i, j] / max(B[i, j], 1e-4), sorted((no[i], no[j]))) for i, j in itertools.combinations(range(len(g)), 2)]
    return [{"no": k, "sans": round(float(a), 4), "oran": round(float(r), 2)} for a, r, k in sorted(s, reverse=True) if a >= PI_SANS and r > PI_ORAN]


def plase_ikili_olc(tahmin_klasoru, src, cikti):
    """Yarıştan önce kaydedilenler, resmî ödemeyle; kombinasyon başına 1 birim."""
    import pandas as pd
    ode = {}
    for f in sorted(glob.glob(os.path.join(src, "data/odeme/*.csv.gz")))[-3:]:
        d = pd.read_csv(f, dtype=str)
        for r in d[d.tur == "PLASE İKİLİ"].itertuples():
            try:
                ode.setdefault((r.tarih, r.hipodrom, str(int(r.kosu))), {})[tuple(sorted(map(int, r.kombo.split("/"))))] = float(r.tutar) / PI_TARIFE
            except (ValueError, AttributeError):
                continue
    with open(cikti, "w", encoding="utf-8") as s:
        for f in sorted(os.listdir(tahmin_klasoru)):
            with open(os.path.join(tahmin_klasoru, f), encoding="utf-8") as g:
                veri = json.load(g)
            for tarih, hipler in veri.items():
                for hip, kosular in hipler.items():
                    for k, v in kosular.items():
                        o = ode.get((tarih, hip, k))
                        for x in v.get("plase_ikili", []) if o and v.get("alindi_dk_kala", -1) > 0 else []:
                            s.write(json.dumps({"tarih": tarih, "hip": hip, "kosu": int(k), **x, "donus": round(o.get(tuple(x["no"]), 0), 3)}, ensure_ascii=False) + "\n")


def plase_ikili_ozet(yol):
    r = [json.loads(x) for x in open(yol, encoding="utf-8")] if os.path.exists(yol) else []
    if not r:
        return ""
    return f"PLASE İKİLİ: {len(r)} kombinasyondan {sum(x['donus'] > 0 for x in r)} tuttu ({sum(x['sans'] for x in r):.1f} bekleniyordu), 100 TL'ye {100 * sum(x['donus'] for x in r) / len(r):.0f} TL."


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
