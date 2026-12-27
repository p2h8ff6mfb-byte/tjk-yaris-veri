"""Atın son 8 koşusu, tek tek ve sırasıyla (27 Aralık 2026): sinir ağının ikinci girdisi.

Özet ölçüler (son 3 ortalaması gibi) koşuların sırasını ve koşullarını siler. Burada her eski koşu bir satır: kaçıncı oldu, kazanana
kaç saniye kaldı, hızı, piyasadaki yeri, sahanın gücü, kilosu, koşu içindeki yeri ve bugünkü koşuya benzerliği (gün, mesafe, pist, şehir, jokey, takı).
Yalnız bugünden önceki günlerin bitirilmiş koşuları girer. Sütunlar z{sıra}_{ölçü}; 0 = en son koşu, koşu yoksa NaN.
"""
import numpy as np
import pandas as pd

K = 8
N = 28
SUTUN = [f"z{j}_{i}" for j in range(K) for i in range(N)]
ORT = dict(ve=(5.79, 3.41), vg=(5.78, 3.36), vk=(.01, 2.05), st=(.5, .321), elo=(.622, .933))      # ortalama, yayılım


def _ham(A):
    from scipy.stats import norm
    sayi = lambda c: pd.to_numeric(A[c], errors="coerce").values.astype("float32")
    ol = lambda c, v: (np.asarray(v, float) - ORT[c][0]) / ORT[c][1]
    o = pd.to_numeric(A.order, errors="coerce")
    o = o.where((o > 0) & (o < 50))
    m = o.groupby(A.rid).transform("count")
    sk = -norm.ppf((o.groupby(A.rid).rank() - .375) / (m + .25))
    d = pd.to_numeric(A.derece, errors="coerce").where(lambda s: s > 30)
    fark = 100 * np.log(d / d.groupby(A.rid).transform("min"))
    iv = 1 / A.ganyan.where(A.ganyan > 1)
    pp = np.log(iv / iv.groupby(A.rid).transform("sum") * m)
    H = [sk, -fark.clip(0, 8) / 3, (sayi("hiz") / 2).clip(-3, 3), (o == 1) * 1., (o <= 3) * 1., (m - 10) / 4, pp.clip(-3, 3),
         ol("elo", A.elo.groupby(A.rid).transform("mean")), (sayi("hp") - 55) / 20, (sayi("kilo") - 56) / 3, sayi("kilo_r") / 3,
         ol("ve", sayi("v_erken")).clip(-3, 3), ol("vg", sayi("v_gec")).clip(-3, 3), ol("vk", sayi("v_kaz")).clip(-3, 3), ol("st", sayi("st_r")).clip(-3, 3),
         sayi("maiden"), sayi("handikap"), sayi("neq") / 2]
    H = np.stack([np.asarray(v, "float32") for v in H], 1)
    var = ~np.isnan(H[:, [2, 6, 11]])
    return np.c_[np.nan_to_num(H), var].astype("float32"), ~np.isnan(np.asarray(sk, float))


def jetonlar(A):
    """A'nın her satırı için K x N değer (float16), SUTUN adlarıyla."""
    n = len(A)
    H, kostu = _ham(A)
    kod = lambda s: pd.factorize(s.astype(str))[0]
    at, pi, jo, hi, eq = kod(A["at"]), kod(A.pist), kod(A.jok), kod(A.hip), kod(A["eq"].fillna(""))
    g, di = A.gun.values, A.dist.fillna(1400).values.astype(float)
    so = np.lexsort((g, at))
    ix = np.full((n, K), -1, "int32")
    bas = np.flatnonzero(np.r_[True, at[so][1:] != at[so][:-1]])
    for b, s in zip(bas, np.r_[bas[1:], n]):
        L = so[b:s]
        gg, ok = g[L], kostu[L]
        for i in range(1, s - b):
            p = L[:i][(gg[:i] < gg[i]) & ok[:i]][-K:][::-1]
            ix[L[i], :len(p)] = p
    T = np.full((n, K, N), np.nan, "float16")
    for j in range(K):
        i = np.flatnonzero(ix[:, j] >= 0)
        q = ix[i, j]
        bag = np.c_[np.log1p(g[i] - g[q]) / 3 - 1, ((di[i] - di[q]) / 400).clip(-3, 3), np.abs(di[i] - di[q]) < 200,
                    pi[i] == pi[q], jo[i] == jo[q], hi[i] == hi[q], eq[i] == eq[q]]
        T[i, j] = np.c_[H[q], bag].astype("float16")
    return pd.DataFrame(T.reshape(n, K * N), columns=SUTUN, index=A.index)
