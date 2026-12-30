"""Koşu anlatımından koşu içi yer (30 Aralık 2026).

tjk-sistem/data/spiker: spikerin anlatımının yazıya dökülmüş hali (Haziran 2023'ten beri, günlük). Her atın koşunun başında ve ortasında
kaçıncı sırada anıldığı, bitiriş sırasıyla karşılaştırılır. Bulgu (Ocak 2025 - Aralık 2026, 11.783 koşu): başta önde olup geri düşen atlar
bizim listede ve piyasada hak ettiğinden az, geriden gelip sırası düzelen atlar fazla şans alıyor (2025 z -5,6, 2026 z -5,2).
Birleşik yüzdeye küçük düzeltme olarak girince, katsayı öbür dönemlerden öğrenilerek 9.356 koşuda: log +2,6 bin (t 3,4), üç yarıyılın üçünde artı,
1. seçim %35,2 -> %35,4, ilk 4 %79,7 -> %79,8. Ağaç modeline ve sinir ağına etken olarak vermek kazandırmadı.
FIRSAT, SAĞLAM FIRSAT, GANYAN-PLASE ve PLASE İKİLİ düzeltmesiz yüzdeyle ölçüldü, onunla çalışır.
"""
import glob
import gzip
import json
import os
import pickle
import re

import numpy as np
import pandas as pd

KATSAYI = {"an_kayip": -.144, "an_ilerle": -.144, "an_n": -.163}
YARI = 3.0
_SAYI = {"bir": 1, "iki": 2, "üç": 3, "dört": 4, "beş": 5, "alti": 6, "yedi": 7, "sekiz": 8, "dokuz": 9, "on": 10}
_NO = re.compile(r"(?:\b(\d{1,2})|\b(on)?\s*(bir|iki|üç|dört|beş|altı|yedi|sekiz|dokuz|on))(?:'?\s*)numara(?:lı|da|yı|ya|nın|sı|dan|)", re.I)


def coz(seg):
    """[(bölüm, sıra, bölümde anılan at sayısı, no)]; bölüm e = ilk %40, o = %40-72. Anlatım okunamıyorsa boş."""
    if len(seg) < 6:
        return []
    txt, T = "", []
    for a, b, x in seg:
        x = x.replace("İ", "i").replace("I", "ı").lower() + " "
        T += list(np.linspace(a, b, len(x)))
        txt += x
    k = int(len(txt) * .55)
    son = re.search(r"kazan(ıyor|dı)|birinci geç|galip", txt[k:])
    bit = T[k + son.start()] if son else T[-1] * .93
    bm = re.search(r"start|başla", txt)
    bas = T[bm.start()] if bm and T[bm.start()] < .3 * T[-1] else 0
    M = []
    for m in _NO.finditer(txt):
        n = int(m[1]) if m[1] else (10 if m[2] else 0) + _SAYI[m[3].replace("ı", "i").replace("̇", "")]
        if 1 <= n <= 24:
            M.append((n, (T[m.start()] - bas) / max(20, bit - bas)))
    if len(M) < 6:
        return []
    r = []
    for w, a, b in (("e", 0, .4), ("o", .4, .72)):
        g = list(dict.fromkeys(n for n, z in M if a <= z < b))
        r += [(w, i, len(g), n) for i, n in enumerate(g, 1)] or [(w, None, 0, None)]
    return r


def oku(src, sakla=None):
    """{(tarih, hip, koşu): çözülmüş anlatım}. sakla: çözülenlerin tutulduğu dosya; yalnız yeni dosyalar okunur."""
    eski = {}
    if sakla and os.path.exists(sakla):
        with open(sakla, "rb") as f:
            eski = pickle.load(f)
    r = {}
    for f in glob.glob(os.path.join(src, "data", "spiker", "2*", "*.json.gz")):
        t, h, k = os.path.basename(f)[:-8].split("_")
        a = (t, h, int(k))
        if a in eski:
            r[a] = eski[a]
            continue
        try:
            with gzip.open(f, "rt", encoding="utf-8") as g:
                r[a] = coz(json.load(g).get("seg") or [])
        except (OSError, ValueError, EOFError):
            continue
    if sakla and len(r) > len(eski):
        os.makedirs(os.path.dirname(sakla) or ".", exist_ok=True)
        with open(sakla, "wb") as f:
            pickle.dump(r, f)
    return r


def at_durumu(hist, anlatim, onceki=None):
    """Her atın son hali: an_kayip, an_ilerle (yakın koşular daha ağır ortalama), an_n (anlatımı olan koşu sayısı)."""
    h = hist[hist.tarih >= "2023-05-01"]
    if onceki:
        h = h[h.tarih < onceki]
    n = h.groupby("rid")["at"].transform("size").values
    o = pd.to_numeric(h.order, errors="coerce").values
    D, g = {}, np.exp(-1 / YARI)
    sira = {a: ({(w, no): i for w, i, _, no in v if no}, {w: k for w, _, k, _ in v}) for a, v in anlatim.items() if v}
    for t, hip, kosu, no, at, nn, od in sorted(zip(h.tarih, h.hip, h.kosu.astype(int), h.no.astype(int), h["at"], n, o), key=lambda x: x[0]):
        s = sira.get((t, hip, kosu))
        if not s:
            continue
        d = D.setdefault(at, [0., 0., 0., 0])
        d[3] += 1
        if od != od:
            continue
        e, m = ((s[0].get((w, no), (s[1][w] + nn) / 2 + .5) - .5) / max(nn, 2) for w in "eo")
        b = (od - .5) / max(nn, 2)
        d[0], d[1], d[2] = d[0] * g + e - b, d[1] * g + m - b, d[2] * g + 1
    return pd.DataFrame([(a, x[0] / x[2] if x[2] else np.nan, x[1] / x[2] if x[2] else np.nan, x[3]) for a, x in D.items()], columns=["at", *KATSAYI]).set_index("at")


def duzelt(d, qb, durum):
    """d: günün atları (rid, at), qb: birleşik yüzde. Dönüş: düzeltilmiş yüzde; birleşiği olmayan koşu boş kalır."""
    x = np.log(qb.clip(lower=1e-9))
    for c, b in KATSAYI.items():
        v = d["at"].map(durum[c])
        if c == "an_n":
            v = v.fillna(0)
        x = x + b * (v.groupby(d.rid).rank(pct=True) - .5).fillna(0)
    p = np.exp(x - x.groupby(d.rid).transform("max"))
    return p / p.groupby(d.rid).transform("sum")
