"""2021-2023 Mayıs sonuçları (data/gecmis, yaristayiz.com gün sayfaları) -> gecmis.py sütunları.

Ganyan bu yıllarda yok (AGF var); sahip adı kısaltılmış olduğundan alınmaz. Orijin ülke ekleri ("KAIZBERT (RU)") ana veriye göre tamamlanır.
"""
import glob
import os
import re

import numpy as np
import pandas as pd

GRP = {"İ": "İngilizler", "A": "Araplar"}
TAKI = re.compile(r"^(?:S?KG|S?GKR|DB|SK|K|DS|BB|OVA|[A-ZÇĞİÖŞÜ]{1,4})$")
sade = lambda s: re.sub(r"\s*\([A-Z]{2,4}\)$", "", str(s)).strip()


def _sure(x):
    m = re.search(r"(?:(\d+)\.)?(\d{1,2})\.(\d{2})$", x)
    return np.nan if not m else int(m[1] or 0) * 60 + int(m[2]) + int(m[3]) / 100


def _sayi(x):
    m = re.search(r"\d+(?:[.,]\d+)?", x)
    return float(m[0].replace(",", ".")) if m else np.nan


def _baslik(b):
    p = b.split("|")
    i = next((k for k, x in enumerate(p) if x.startswith("₺")), len(p))
    grp = next((x for x in p[i:] if re.fullmatch(r"\d\+?[İA]", x)), "")
    pist = next((x for x in p[i:] if re.match(r"\d{3,4} (Kum|Çim|Sentetik)", x)), "")
    m = re.match(r"(\d{3,4}) (\w+)(?: - (.*))?", pist)
    g = f"{grp[0]}{' ve Yukarı' if '+' in grp else ' Yaşlı'} {GRP[grp[-1]]}" if grp else None
    return " ".join(p[:i]), g, float(m[1]) if m else np.nan, m[2] if m else None


ILK_AY = "2022-01"      # 2021 arşivde duruyor ama modele ek faydası kanıtlanmadı (24 Aralık 2026: t 1,7)


def oku(klasor):
    fs = [f for f in sorted(glob.glob(klasor + "/20*.csv.gz")) if os.path.basename(f) >= ILK_AY]
    if not fs:
        return None
    G = pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False) for f in fs], ignore_index=True)
    B = {b: _baslik(b) for b in G.baslik.unique()}
    r = []
    for x in G.itertuples(index=False):
        a, j = x.at.split("|"), x.jokey.split("|")
        no = next((int(t) for t in a if t.isdigit()), None)
        yi = next((k for k, t in enumerate(a) if re.fullmatch(r"\d+y(?: +\w){1,2}", t)), None)
        if no is None or yi is None or yi < 1:
            continue
        e = yi + 1
        while e < len(a) and TAKI.match(a[e]) and "/" in a[e + 1:]:
            # son takı ile baba adı ayrımı: "/" işaretinden hemen önceki parça babadır
            if a[e + 1] == "/":
                break
            e += 1
        eq = " ".join(t for t in a[yi + 1:e] if t != "OVA")
        s = a.index("/") if "/" in a else None
        kg = next((_sayi(j[k - 1]) for k, t in enumerate(j) if t == "Kg" and k), np.nan)
        jok = next((j[k - 2] for k, t in enumerate(j) if t == "Kg" and k > 1 and not re.match(r"\d", j[k - 2])), a[-1])
        ant = x.sahip_ant.split("|/|")[-1] if "|/|" in x.sahip_ant else None
        tip, grp, dist, pist = B[x.baslik]
        r.append((x.tarih, x.hip, int(x.kosu), dist, pist, grp, tip, a[yi - 1], no, float(x.sira) if x.sira.isdigit() else np.nan, _sure(x.derece), kg,
                  _sayi(x.hnd), eq, a[s - 1] if s else None, a[s + 1] if s and s + 2 < len(a) else None, ant, jok, "(AP)" in x.jokey, re.sub(" +", " ", a[yi]),
                  _sayi(x.st), _sayi(x.agf.split("(")[0]), x.derece == "" and x.sira == ""))
    D = pd.DataFrame(r, columns="tarih hip kosu dist pist grp tip at no order derece kilo hp eq baba anne ant jok apr yas start agf bos".split())
    return D[~(D.order.isna() & D.derece.isna())].drop(columns="bos")        # koşmayanlar


def ekle(A, klasor):
    """Eski yılları A'nın önüne ekler; A'da olup eksik kalan 2023 Ocak-Mayıs alanlarını doldurur."""
    D = oku(klasor)
    if D is None:
        return A
    def es(c):
        s = A[c].dropna().astype(str)
        return s.groupby(s.map(sade)).agg(lambda v: v.value_counts().index[0])
    for c in ("at", "baba", "anne"):
        m = es(c)
        D[c] = D[c].map(lambda v: m.get(sade(v), v) if isinstance(v, str) else v)
    k = ["tarih", "hip", "kosu", "no"]
    D = D.drop_duplicates(k, keep="last")
    ilk = A.tarih.min()
    dol = ["dist", "pist", "grp", "tip", "eq", "anne", "start", "agf", "hp"]
    A = A.merge(D[k + ["at"] + dol].rename(columns={c: c + "_e" for c in dol + ["at"]}), on=k, how="left")
    ayni = A["at"].map(sade) == A.at_e.map(sade)
    for c in dol:
        A[c] = A[c].where(A[c].notna(), A[c + "_e"].where(ayni))
    A = A.drop(columns=[c + "_e" for c in dol + ["at"]])
    Y = D[D.tarih < ilk].copy()
    Y["ekuri"] = 0.0
    # Gerçek ganyan yok: AGF payının karşılığı olan oran, yalnız ara hesapta (beklenen sıra, eğitim ağırlığı) kullanılır, hiçbir yerde gösterilmez.
    Y["ganyan"] = (71.4 / Y.agf.where(Y.agf > 0)).clip(1.05, 200)
    A = pd.concat([Y, A], ignore_index=True)
    # sabit orijin bilgileri ana veriden
    ata = {"anneba": "anne", "bababa": "baba", "yet": "at"}
    for h, anahtar in ata.items():
        m = A.dropna(subset=[h, anahtar]).drop_duplicates(anahtar, keep="last").set_index(anahtar)[h]
        A[h] = A[h].where(A[h].notna(), A[anahtar].map(m))
    return A


def bosluk_doldur(A, src, klasor):
    """Ana kaynakta hiç olmayan günler (1-21 Ekim 2026, 378 koşu; 28 Aralık'ta fark edildi).

    Sonuç, kilo, derece, ganyan tjk-sistem data/temiz'den; baba, sahip, antrenör, kulvar data/program'dan;
    mesafe, pist, sınıf, takı, anne, AGF bu deponun yaristayiz arşivinden (data/gecmis/ek-AAAA-AA.csv.gz)."""
    k = ["tarih", "hip", "kosu", "no"]
    for f in sorted(glob.glob(os.path.join(klasor, "ek-*.csv.gz"))):
        ay = os.path.basename(f)[3:10]
        T, P = (os.path.join(src, "data", d, ay + ".csv.gz") for d in ("temiz", "program"))
        if not (os.path.exists(T) and os.path.exists(P)):
            continue
        E = pd.read_csv(f)
        E = E[~E.tarih.isin(A.tarih.unique())]
        T = pd.read_csv(T).rename(columns={"hipodrom": "hip", "sira": "order", "jokey": "jok", "derece_sn": "derece", "hnd": "hp", "apranti": "apr"})
        P = pd.read_csv(P).rename(columns={"hipodrom": "hip", "antrenor": "ant", "st": "start", "yas_ham": "yas"})
        Y = E.merge(T[~T.kosmadi.astype(bool)][k + ["order", "jok", "apr", "kilo", "derece", "ganyan", "hp"]], on=k)
        Y = Y.merge(P[k + ["yas", "baba", "sahip", "ant", "start", "kgs"]].drop_duplicates(k), on=k, how="left")
        if not len(Y):
            continue
        for c in ("at", "baba"):
            m = A[c].dropna().astype(str).drop_duplicates(keep="last")
            m = dict(zip(m.map(sade), m))
            Y[c] = Y[c].map(lambda v: m.get(sade(v), v) if isinstance(v, str) else v)
        Y["ekuri"], Y["ant_guncel"], Y["eq"] = 0.0, Y.ant, Y["eq"].fillna("")
        for c in ("yet", "anneba", "bababa", "dogum", "cins"):
            if c in A:
                Y[c] = Y["at"].map(A.dropna(subset=[c]).drop_duplicates("at", keep="last").set_index("at")[c])
        for c in ("order", "ganyan", "derece", "kilo", "hp", "kgs", "start", "dist", "agf"):
            Y[c] = pd.to_numeric(Y[c], errors="coerce")
        Y["hp"] = Y.hp.where(Y.hp > 0)
        A = pd.concat([A, Y[[c for c in Y if c in A]]], ignore_index=True).sort_values("tarih", kind="stable", ignore_index=True)
        print("boş günler dolduruldu:", ay, Y.groupby(["tarih", "hip"]).kosu.nunique().sum(), "koşu")
    return A
