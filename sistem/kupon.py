"""Altılı için ayak genişliği: her ayağa eşit at yazmak yerine, belirsiz koşuya çok, net koşuya az at.

Bütçe = toplam kombinasyon sayısı. Her adımda, eklenen kombinasyona göre tutma şansını en çok artıran ayak genişletilir.
Oran 2025-2026'da 2.656 altılıda ölçüldü (birleşik olasılıklarla): her ayağa 3 at %11,1; aynı 729 kombinasyon bu yöntemle %15,1.
"""
import numpy as np

GECMIS = {100: 5.3, 250: 8.8, 500: 12.6}        # bütçe -> geçmişte altılının tutma yüzdesi


def ayaklar(olasiliklar, butce):
    """olasiliklar: ayak başına büyükten küçüğe sıralı olasılık dizileri. Dönüş: ayak başına at sayısı."""
    n = [1] * len(olasiliklar)
    while True:
        en = None
        for i, p in enumerate(olasiliklar):
            if n[i] < len(p) and np.prod(n) // n[i] * (n[i] + 1) <= butce:
                v = np.log(sum(p[:n[i] + 1]) / sum(p[:n[i]])) / np.log((n[i] + 1) / n[i])
                if en is None or v > en[0]:
                    en = (v, i)
        if en is None:
            return n
        n[en[1]] += 1


def kac_at(g, hedef=.75):
    """Kazananı içeride tutmak için yazılacak atlar: olasılık toplamı hedefi geçene kadar baştan alınır. Dönüş: (numaralar, olasılık).

    Mayıs - Aralık 2026, 3.7 bin koşu (model görmeden): ortalama 4,1 at, kazanan %80-81 içerideydi; yazan ihtimalle uyumlu.
    """
    v = g.qb if g.qb.notna().all() else g.q
    v = (v / v.sum()).sort_values(ascending=False)
    n = min(int((v.cumsum() < hedef).sum()) + 1, len(v))
    return g.no.loc[v.index[:n]].astype(int).tolist(), float(v.iloc[:n].sum())


def kuponlar(x):
    """x: bir hipodromun bir günü (kosu, no, q, qb). Dönüş: [(ilk koşu, bütçe, kombinasyon, [ayak başına no listesi], şans)]."""
    ks = sorted(int(k) for k in x.kosu.unique())
    if len(ks) < 6:
        return []
    r = []
    for b in sorted({0, len(ks) - 6}):
        leg = ks[b:b + 6]
        if leg[-1] - leg[0] != 5:
            continue
        P = []
        for k in leg:
            g = x[x.kosu == k]
            v = g.qb if g.qb.notna().all() else g.q
            v = (v / v.sum()).sort_values(ascending=False)
            P.append((v.tolist(), g.no.loc[v.index].astype(int).tolist()))
        for butce in GECMIS:
            n = ayaklar([p for p, _ in P], butce)
            r.append((leg[0], butce, int(np.prod(n)), [no[:m] for (_, no), m in zip(P, n)], float(np.prod([sum(p[:m]) for (p, _), m in zip(P, n)]))))
    return r
