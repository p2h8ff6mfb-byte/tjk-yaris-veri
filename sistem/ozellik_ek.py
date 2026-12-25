"""Takı değişimi, kulvar, galop jokeyi/yeri ve ırk-cinsiyet özellikleri. Kural aynı: her satır yalnız önceki günleri görür.

`_rs`: koşu sonrası performans artığı (atın gücüne göre beklenenden sapma, + iyi). `hiz`: derece puanı (+ hızlı).
"""
import glob
from collections import defaultdict

import numpy as np
import pandas as pd

TAKILAR = {'KG', 'SKG', 'K', 'SK', 'DB', 'DS', 'GKR', 'SGKR', 'ÖG', 'YP', 'BB', 'TGK'}


def jokey_eslesir(kisa, tam):
    """'MÜS.ÇELİK' <-> 'MÜSLÜM ÇELİK', 'M.S.ÇELİK' <-> 'MEHMET SALİH ÇELİK'."""
    if not isinstance(kisa, str) or not isinstance(tam, str):
        return False
    k, t = kisa.replace(' ', '').split('.'), tam.split()
    return len(t) >= 2 and k[-1] == t[-1] and len(k) - 1 <= len(t) - 1 and all(b.startswith(a) for a, b in zip(k[:-1], t))


def galop_tablo(S):
    from .idman import galop_oku
    G = galop_oku(S)
    G['gun'] = pd.to_datetime(G['it']).map(pd.Timestamp.toordinal)
    zs = []
    for c in ['p400', 'p600', 'p800', 'p1000']:
        v = pd.to_numeric(G[c], errors='coerce')
        g = v.groupby([G.hip, G.pist, G.durum])
        zs.append((-(v - g.transform('median')) / (g.transform('std') + .3)).clip(-3, 3))
    G['z'] = pd.concat(zs, axis=1).mean(axis=1)
    G['yer'] = G.hip.map(lambda x: str(x).translate(str.maketrans('İıŞşĞğÜüÖöÇç', 'IiSsGgUuOoCc')).lower())
    return {a: (x.gun.values, x.z.values, x.jokey.values, x.yer.values, x.pist.values) for a, x in G.sort_values('gun', kind='stable').groupby('at')}


def ek_ozellik(A, S):
    N = len(A)
    F = {}

    def f(k):
        if k not in F:
            F[k] = np.full(N, np.nan)
        return F[k]
    GAL = galop_tablo(S)
    GB = pd.Timestamp('2026-02-01').toordinal()
    M = {c: A[c].values for c in ['at', 'jok', 'ant', 'eqs', 'st_r', 'st_b', 'hip', 'pist', 'db', 'arap', 'cin', 'ya', 'gun', '_rs', 'hiz', 'v_on']}
    kar = A.groupby('rid').cin.transform(lambda s: float((s > 0).any() and (s == 0).any())).values
    AY = pd.to_datetime(A.tarih).dt.month.values       # 12,1,2 kış; 3-5 ilkbahar; 6-8 yaz; 9-11 sonbahar
    TK = [frozenset(str(e).split()) & TAKILAR for e in M['eqs']]
    H = defaultdict(list)                               # at -> [(rs, hiz, takı, st_r, gun)]
    P = defaultdict(lambda: [0, 0.])                    # toplum ortalamaları
    o = lambda k, m: (lambda s: 0. if s is None else s[1] / (s[0] + m))(P.get(k))
    def irk(i): return M['arap'][i]
    def stil(i): return -1 if M['v_on'][i] != M['v_on'][i] else int(M['v_on'][i] > .62) + int(M['v_on'][i] > .38)

    def anahtar(i, h):
        """(özellik adı, toplum anahtarı, küçültme) listesi; hem okurken hem güncellerken aynı."""
        r = [('k_irk', ('g', M['hip'][i], M['pist'][i], M['db'][i], irk(i), M['st_b'][i]), 60),
             ('k_stil', ('ks', M['pist'][i], M['db'][i], stil(i), M['st_b'][i]), 100),
             ('cin_gen', ('c', irk(i), M['pist'][i], M['db'][i], M['cin'][i], kar[i]), 200),
             ('cin_mev', ('cm', AY[i] // 3 % 4, M['cin'][i], kar[i]), 200),
             ('ya_gen', ('y', irk(i), M['db'][i], M['ya'][i], M['cin'][i]), 200)]
        if h:
            e, y = h[-1][2], TK[i]
            if e != y:
                r.append(('tk_ant', ('ta', M['ant'][i]), 40))
        return r

    def degisim(i, h):
        e, y = h[-1][2], TK[i]
        hepsi = frozenset().union(*[x[2] for x in h])
        return [(t, 'ilk' if t not in hepsi else 'ek') for t in y - e] + [(t, 'cik') for t in e - y]
    gunler = A.groupby('gun').indices
    for g in sorted(gunler):
        idx = np.sort(gunler[g])
        kayit = []
        for i in idx:
            a = M['at'][i]
            h = H.get(a) or []
            ks = anahtar(i, h)
            for ad, k, m in ks:
                f(ad)[i] = o(k, m)
            dg = []
            if h:
                rs = np.array([x[0] for x in h])
                hz = np.array([x[1] for x in h])
                y, e = TK[i], h[-1][2]
                dg = degisim(i, h)
                f('tk_deg')[i] = len(dg)
                f('tk_gen')[i] = sum(o(('t', t, n, irk(i)), 150) for t, n in dg)
                # atın kendi geçmişi: takı varken / yokken fark
                fr = fh = dr = dh = 0.
                kan = 0
                hm = np.nanmean(hz) if np.isfinite(hz).any() else np.nan
                deg = {t for t, _ in dg}
                for t in y | e | frozenset().union(*[x[2] for x in h]):
                    v = np.array([t in x[2] for x in h])
                    n1, n0 = v.sum(), (~v).sum()
                    if not n1 or not n0:
                        continue
                    d = (rs[v].sum() / (n1 + 2) - rs[~v].sum() / (n0 + 2))
                    q = np.nan_to_num(hz - hm)
                    u = q[v].sum() / (n1 + 2) - q[~v].sum() / (n0 + 2)
                    s = 1 if t in y else -1
                    fr += s * d / 2
                    fh += s * u / 2
                    if t in deg:
                        dr += s * d
                        dh += s * u
                        kan = max(kan, min(n1, n0))
                f('tk_kendi')[i], f('tk_kendi_hiz')[i] = fr, fh
                f('tk_deg_kendi')[i], f('tk_deg_hiz')[i], f('tk_kanit')[i] = dr, dh, kan
                # kulvar: bugünkü çıkışa benzer kulvarlardaki geçmiş
                s0 = M['st_r'][i]
                sr = np.array([x[3] for x in h])
                ok = np.isfinite(sr)
                if s0 == s0 and ok.any():
                    w = np.exp(-((sr[ok] - s0) / .25) ** 2 / 2)
                    f('k_benzer')[i] = (w * rs[ok]).sum() / (w.sum() + 2) - rs[ok].sum() / (ok.sum() + 2)
                    c = sr[ok] - .5
                    eg = (c * rs[ok]).sum() / ((c ** 2).sum() + .5)
                    f('k_egim')[i] = eg * (s0 - .5)
                    q = np.nan_to_num(hz[ok] - hm)
                    f('k_hiz')[i] = (c * q).sum() / ((c ** 2).sum() + .5) * (s0 - .5)
            # galop: jokeyi, yeri, son koşudan bu yana gelişim
            gj = None
            G = GAL.get(a) if g >= GB else None
            if G is not None:
                e_ = np.searchsorted(G[0], g)
                b_ = np.searchsorted(G[0], g - 45)
                if e_ > b_:
                    z, jk, yr, ps = G[1][:e_], G[2][:e_], G[3][:e_], G[4][:e_]
                    ay = np.array([jokey_eslesir(M['jok'][i], x) for x in jk])
                    f('gj_n')[i] = ay[b_:].sum()
                    f('gj_son')[i] = float(ay[-1])
                    zz = np.isfinite(z)
                    gm = z[zz].mean() if zz.any() else 0
                    f('gj_fark')[i] = (z[ay & zz] - gm).sum() / ((ay & zz).sum() + 2)
                    f('gy_oran')[i] = (yr[b_:] == M['hip'][i]).mean()
                    f('gy_pist')[i] = (ps[b_:] == M['pist'][i]).mean()
                    gj = jk[-1]
                    f('gj_gen')[i] = o(('gj', gj), 40)
                    f('gy_gen')[i] = o(('gy', yr[-1], M['hip'][i]), 60)
                    sz, sg = z[b_:][zz[b_:]], G[0][b_:e_][zz[b_:]]
                    if len(sz) >= 3:
                        t = (sg - sg.mean()) / 7
                        f('g_egim')[i] = (t * (sz - sz.mean())).sum() / ((t ** 2).sum() + 2)
                    if h:
                        yeni, eski = z[zz & (G[0][:e_] > h[-1][4])], z[zz & (G[0][:e_] <= h[-1][4])][-6:]
                        if len(yeni) and len(eski):
                            f('g_gelisim')[i] = yeni.mean() - eski.mean()
            if M['_rs'][i] == M['_rs'][i]:
                kayit.append((i, a, ks, dg, gj, G[3][e_ - 1] if gj is not None else None))
        for i, a, ks, dg, gj, gy in kayit:
            r = M['_rs'][i]
            ak = [k for _, k, _ in ks] + [('t', t, n, irk(i)) for t, n in dg]
            if gj is not None:
                ak += [('gj', gj), ('gy', gy, M['hip'][i])]
            for k in ak:
                P[k][0] += 1
                P[k][1] += r
            H[a].append((r, M['hiz'][i], TK[i], M['st_r'][i], g))
    for k, v in F.items():
        A[k] = v
    A['dk'] = ((A.cin == 0) & (kar == 1)).astype(float)                 # erkeklere karşı koşan dişi
    A['dk_ks'] = A.dk * np.isin(AY, [12, 1, 2, 3, 4, 5])                # ... kış ve ilkbaharda
    A['ilk_k'] = (A.n_kosu == 0).astype(float)                           # ilk koşusu: model az puan veriyor, beklenenden sık kazanıyor
    A['nk_r'] = A.n_kosu.groupby(A.rid).rank(pct=True)                   # koşudaki tecrübe sırası: ana model çok koşana fazla, az koşana az veriyor
    A['kosu20'] = (A.n_kosu >= 20).astype(float)                         # çok koşmuş at: model fazla puan veriyor
    return A
