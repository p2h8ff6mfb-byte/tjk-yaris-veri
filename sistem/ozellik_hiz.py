"""Derece, form ve sıklık etkenleri (24 Aralık 2026 ölçümü). Her satır yalnız atın önceki günlerdeki koşularını görür.

Bulgular: son derecelere ağırlık veren ORTALAMA hız, en iyi dereceden çok daha belirleyici.
"""
import numpy as np
import pandas as pd

ADLAR = (["hz_omur", "hz_omur_en", "hz_10", "hz_ort5", "hz_std", "hz_2en", "hz_agirlik", "hz_yil_en", "hz_yil_ort"]
         + [f"hz_{a}_{b}" for a in ("pist", "mes", "pm", "ayni", "sehir") for b in ("en", "ort", "son", "n")]
         + ["fk1", "fk3", "fk6", "fk_en", "gl_omur", "gl_sinif", "rs_agirlik", "rs3", "hp_kaz", "ara_ort", "ara_fark"])


def _sonk(W, k):
    """Her satırda işaretli son k koşu."""
    return W & (W[:, ::-1].cumsum(1)[:, ::-1] <= k)


def _ort(W, v):
    n = W.sum(1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > 0, (W * v).sum(1) / n, np.nan)


def _enb(W, v):
    m = np.where(W, v, -np.inf).max(1)
    return np.where(np.isfinite(m), m, np.nan)


def derece_ozellik(A):
    """A: ozellik() tablosu (hiz, gun, sinif, _rs hazır). Aynı index'le yeni sütunlar döner."""
    d = pd.to_numeric(A.derece, errors="coerce").where(lambda s: s > 30)
    kaz = d.where(A.order == 1).groupby(A.rid).transform("min")
    T = pd.DataFrame({"at": A["at"].values, "gun": A.gun.values, "hip": pd.factorize(A.hip)[0], "pist": pd.factorize(A.pist)[0], "dist": A.dist.values.astype(float),
                      "hiz": A.hiz.values.astype(float), "fk": ((d / kaz - 1) * 100).clip(0, 12).values, "w": (A.order == 1).values.astype(float), "hp": A.hp.values.astype(float),
                      "sinif": A.sinif.values.astype(float), "rs": A["_rs"].values.astype(float), "kos": (A.order.notna() | d.notna()).values})
    kod = pd.factorize(T["at"])[0]
    sira = np.lexsort((T.gun.values, kod))
    kod = kod[sira]
    M = {c: T[c].values[sira] for c in T if c != "at"}
    bas = np.flatnonzero(np.r_[True, kod[1:] != kod[:-1]])
    son = np.r_[bas[1:], len(kod)]
    F = {a: np.full(len(T), np.nan) for a in ADLAR}
    for b, s in zip(bas, son):
        if s - b < 2:
            continue
        x = {c: v[b:s] for c, v in M.items()}
        yer = sira[b:s]
        g = x["gun"].astype(float)
        ga = g[:, None] - g[None, :]
        L = (ga > 0) & x["kos"][None, :]
        if not L.any():
            continue

        def yaz(a, v):
            F[a][yer] = v
        hv = ~np.isnan(x["hiz"])
        h = np.where(hv, x["hiz"], 0.)
        W = L & hv[None, :]
        yaz("hz_omur", _ort(W, h)); yaz("hz_omur_en", _enb(W, h))
        W10, W8 = _sonk(W, 10), _sonk(W, 8)
        o10 = _ort(W10, h)
        yaz("hz_10", o10)
        n10 = W10.sum(1)
        yaz("hz_std", np.where(n10 >= 3, np.sqrt(np.maximum(_ort(W10, h * h) - o10 ** 2, 0)), np.nan))
        s8 = np.sort(np.where(W8, h, -np.inf), axis=1)
        yaz("hz_2en", np.where(n10 >= 3, s8[:, -2], np.nan))
        with np.errstate(all="ignore"):
            yaz("hz_ort5", np.nanmedian(np.where(_sonk(W, 5), h, np.nan), axis=1) if W.any() else np.nan)
            a = np.where(W, .5 ** (ga / 60.), 0.)
            top = a.sum(1)
            yaz("hz_agirlik", np.where(top > 1e-12, (a * h).sum(1) / np.maximum(top, 1e-12), np.nan))
        Wy = W & (ga <= 365)
        yaz("hz_yil_en", _enb(Wy, h)); yaz("hz_yil_ort", _ort(Wy, h))
        ayh, ayp = x["hip"][:, None] == x["hip"][None, :], x["pist"][:, None] == x["pist"][None, :]
        dd = np.abs(x["dist"][:, None] - x["dist"][None, :])
        for ad, C in (("pist", ayp), ("mes", dd <= 100), ("pm", ayp & (dd <= 100)), ("ayni", ayh & ayp & (dd == 0)), ("sehir", ayh)):
            Q = W & C
            n = Q.sum(1).astype(float)
            yaz(f"hz_{ad}_en", _enb(Q, h)); yaz(f"hz_{ad}_ort", _ort(Q, h)); yaz(f"hz_{ad}_son", _ort(_sonk(Q, 3), h)); yaz(f"hz_{ad}_n", np.where(n > 0, n, np.nan))
        fv = ~np.isnan(x["fk"])
        fk = np.where(fv, x["fk"], 0.)
        W = L & fv[None, :]
        for k in (1, 3, 6):
            yaz(f"fk{k}", _ort(_sonk(W, k), fk))
        yaz("fk_en", -_enb(_sonk(W, 6), -fk))
        n, w = L.sum(1), x["w"]
        var = n > 0
        yaz("gl_omur", np.where(var, ((L * w).sum(1) + 1) / (n + 10), np.nan))
        S = L & (x["sinif"][:, None] == x["sinif"][None, :])
        yaz("gl_sinif", np.where(var, ((S * w).sum(1) + .5) / (S.sum(1) + 5), np.nan))
        rv = ~np.isnan(x["rs"])
        r = np.where(rv, x["rs"], 0.)
        W = L & rv[None, :]
        a = np.where(W, .5 ** (ga / 45.), 0.)
        yaz("rs_agirlik", np.where(W.any(1), (a * r).sum(1) / (a.sum(1) + .5), np.nan)); yaz("rs3", _ort(_sonk(W, 3), r))
        yaz("hp_kaz", x["hp"] - _enb(L & (w > 0)[None, :] & ~np.isnan(x["hp"])[None, :], np.nan_to_num(x["hp"])))
        # son 5 koşunun ortalama aralığı ve bugünkü aradan farkı
        W5 = _sonk(L, 5)
        ilk, sn = np.where(W5, g[None, :], np.inf).min(1), np.where(L, g[None, :], -np.inf).max(1)
        with np.errstate(invalid="ignore"):
            ara = np.where(n >= 3, (sn - ilk) / np.maximum(W5.sum(1) - 1, 1), np.nan)
            yaz("ara_ort", ara); yaz("ara_fark", np.where(n >= 3, g - sn, np.nan) - ara)
    return pd.DataFrame(F, index=A.index)


def kilo_hiz_en(A):
    """Son 6 koşunun en iyi hızı, bugünkü kiloya göre düzeltilmiş (1 kg = %0,088 hız). Yalnız önceki günler."""
    kod = pd.factorize(A["at"])[0]
    o = np.lexsort((A.gun.values, kod))
    k2, g, kg, h, r = kod[o], A.gun.values[o], A.kilo.values[o].astype(float), A.hiz.values[o].astype(float), A._rs.values[o].astype(float)
    F = np.full(len(A), np.nan)
    bas = np.flatnonzero(np.r_[True, k2[1:] != k2[:-1]])
    for b, s in zip(bas, np.r_[bas[1:], len(A)]):
        for i in range(b + 1, s):
            if kg[i] != kg[i]:
                continue
            p = np.arange(b, i)
            p = p[(g[b:i] < g[i]) & ~np.isnan(r[b:i])][-20:]
            v = h[p] - .088 * (kg[i] - kg[p])
            v = v[~np.isnan(v)][-6:]
            if len(v):
                F[o[i]] = v.max()
    return F


def kosu_ici_sira(A, v):
    """Koşu içinde 0 etrafında yüzdelik sıra; bilgisi olmayan ortada sayılır."""
    return (pd.Series(v, index=A.index).groupby(A.rid).rank(pct=True) - .5).fillna(0)


def kilo_farki(A):
    """Bugünkü kilo eksi son 6 koşunun ortalaması. Yalnız önceki günler."""
    kod = pd.factorize(A["at"])[0]
    o = np.lexsort((A.gun.values, kod))
    k2, g, kg, r = kod[o], A.gun.values[o], A.kilo.values[o].astype(float), A._rs.values[o].astype(float)
    F = np.full(len(A), np.nan)
    bas = np.flatnonzero(np.r_[True, k2[1:] != k2[:-1]])
    for b, s in zip(bas, np.r_[bas[1:], len(A)]):
        for i in range(b + 1, s):
            v = kg[b:i][(g[b:i] < g[i]) & ~np.isnan(r[b:i])]
            v = v[~np.isnan(v)][-6:]
            if len(v):
                F[o[i]] = kg[i] - v.mean()
    return F
