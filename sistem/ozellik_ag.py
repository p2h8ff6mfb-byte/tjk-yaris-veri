"""Ağ puanı (25 Aralık 2026): bütün koşular tek hesapta birbirine bağlanır.

performans = koşu + at + at×pist + at×mesafe + jokey + antrenör + baba + anne + takı + at×takı   (sırtlı en küçük kareler)

Koşu etkisi serbest olduğu için günün pist hızı, tempo ve saha gücü ayıklanır; bir rakibin sonraki koşuları, ona karşı alınmış
eski sonucun değerini de günceller. at×takı, atın o takıyla kendi ortalamasından ne kadar iyi koştuğudur (az koşuda sıfıra çekilir).
Dört sürüm: rs sıralama (yarı ömür 180 gün), rh süre (180), rk sıralama kısa hafıza (45), ru uzun hafıza (700).
Her satır yalnız önceki günleri görür.
"""
import numpy as np
import pandas as pd
import scipy.sparse as sp

TAKI = ["KG", "SKG", "SK", "DB", "K", "DS", "GKR"]
SIRT = dict(at=1., atp=6., atm=8., jok=25., ant=25., baba=15., anne=8., tak=50., att=5.)
SURUM = {"rs": ("s", 180, 900), "rh": ("h", 180, 900), "rk": ("s", 45, 400), "ru": ("s", 700, 1800)}   # ölçü, yarı ömür, pencere (gün)
PARCA = ("at", "ped", "jok", "tak", "ant", "ori", "top", "n")
UZUN = ("at", "ped", "jok", "tak", "top")
ADIM = 3


def adlar(parca):
    """Modele giren sütunlar; rk ve ru için küçük parçalar kullanılmaz."""
    return [f"{o}_{parca}" for o in SURUM if o in ("rs", "rh") or parca in UZUN or parca in ("topf", "atf")]


def _tasarim(A):
    n, r = len(A), np.arange(len(A))
    kod = lambda c: pd.factorize(A[c].astype(str))[0]
    at, pi, md = kod("at"), kod("pist"), np.digitize(A.dist.fillna(1400), [1250, 1500, 1850])
    E = [set(str(e).split()) for e in A["eq"].fillna("")]
    s = np.array([(i, t) for i in range(n) for t, x in enumerate(TAKI) if x in E[i]], dtype=int).reshape(-1, 2)
    R, C, blok, of = [], [], {}, 0
    for ad, satir, k in (("at", r, at), ("atp", r, at * 10 + pi), ("atm", r, at * 10 + md), ("jok", r, kod("jok")), ("ant", r, kod("ant")),
                         ("baba", r, kod("baba")), ("anne", r, kod("anne")), ("tak", s[:, 0], s[:, 1]), ("att", s[:, 0], at[s[:, 0]] * 10 + s[:, 1])):
        k, u = pd.factorize(k)
        R.append(satir); C.append(k + of); blok[ad] = (of, of + len(u)); of += len(u)
    R, C = np.concatenate(R), np.concatenate(C)
    lam = np.zeros(of)
    for k, (a, b) in blok.items():
        lam[a:b] = SIRT[k]
    return sp.csr_matrix((np.ones(len(R)), (R, C)), shape=(n, of)), lam, blok


def _coz(X, y, w, rc, lam, b0, it=60, tol=1e-3):
    """Koşu etkisi ağırlıklı ortalamayla çıkarılmış sırtlı regresyon, eşlenik gradyan."""
    nr = rc.max() + 1
    W = np.bincount(rc, w, nr)
    W[W == 0] = 1
    P = lambda v: w * (v - (np.bincount(rc, w * v, nr) / W)[rc])
    Xt = X.T.tocsr()
    g = lambda b: Xt @ P(X @ b) + lam * b
    d, rh, b = Xt @ w + lam, Xt @ P(y), b0.copy()
    r = rh - g(b)
    z = r / d
    p, rz, r0 = z.copy(), r @ z, np.sqrt(rh @ (rh / d)) + 1e-9
    for _ in range(it):
        if np.sqrt(rz) < tol * r0:
            break
        q = g(p)
        a = rz / (p @ q)
        b += a * p
        r -= a * q
        z = r / d
        n = r @ z
        p, rz = z + n / rz * p, n
    return b


def olcu(A, tur):
    """Koşu içi performans, taşıdığı kiloya göre düzeltilmiş. h: süre (% hız), s: bitiriş sırası (normal puan)."""
    kilo = (A.kilo - A.kilo.groupby(A.rid).transform("mean")).fillna(0)
    if tur == "h":
        d = pd.to_numeric(A.derece, errors="coerce").where(lambda s: s > 30)
        v = 100 * np.log(A.dist / d)
        v = v - v.groupby(A.rid).transform("median")
        return (v.where(v.groupby(A.rid).transform("count") >= 4).clip(-5, 3) + .088 * kilo).values.astype(float)
    from scipy.stats import norm
    o = A.order.where(A.order < 50)
    k, m = o.groupby(A.rid).rank(), o.groupby(A.rid).transform("count")
    return (-pd.Series(norm.ppf((k - .375) / (m + .25)), index=A.index).where(m >= 4) + .04 * kilo).values.astype(float)


def ag_ozellik(A, son=None):
    """son verilirse yalnız o günden (gun sayısı) sonraki satırlar hesaplanır: saklanan modelle çalışırken geçmişi yeniden kurmaya gerek yok."""
    X, lam, bl = _tasarim(A)
    gun, rid, n = A.gun.values, pd.factorize(A.rid)[0], len(A)
    F = {}
    for ad, (tur, yari, pencere) in SURUM.items():
        y = olcu(A, tur)
        ok = ~np.isnan(y)
        f = {k: np.full(n, np.nan) for k in PARCA}
        b = np.zeros(X.shape[1])
        gunler = [(g, g + ADIM) for g in range(int(gun.min()) + 60, int(gun.max()) + 1, ADIM)] if son is None else [(int(g), int(g) + 1) for g in np.unique(gun[gun >= son])]
        for g, g2 in gunler:
            t = np.flatnonzero((gun >= g) & (gun < g2))
            i = np.flatnonzero(ok & (gun < g) & (gun >= g - pencere))
            if not len(t) or not len(i):
                continue
            w = .5 ** ((g - gun[i]) / yari)
            b = _coz(X[i], y[i], w, pd.factorize(rid[i])[0], lam, b)
            x = X[t]
            c = {k: x[:, u:v] @ b[u:v] for k, (u, v) in bl.items()}
            f["at"][t], f["ped"][t], f["jok"][t], f["ant"][t] = c["at"], c["atp"] + c["atm"], c["jok"], c["ant"]
            f["ori"][t], f["tak"][t] = c["baba"] + c["anne"], c["tak"] + c["att"]
            f["top"][t] = sum(c.values())
            u, v = bl["at"]
            f["n"][t] = x[:, u:v] @ np.bincount(X[i][:, u:v].indices, w, v - u)
        F.update({f"{ad}_{k}": v for k, v in f.items()})
    F = pd.DataFrame(F, index=A.index)
    for ad in SURUM:
        F[f"{ad}_topf"] = F[f"{ad}_top"] - F[f"{ad}_top"].groupby(A.rid).transform("max")
        F[f"{ad}_atf"] = F[f"{ad}_at"] - F[f"{ad}_at"].groupby(A.rid).transform("mean")
    return F
