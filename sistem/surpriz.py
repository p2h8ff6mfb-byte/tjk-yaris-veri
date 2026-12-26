"""Sürpriz düzeltmesi ve günün sürprizleri (27 Aralık 2026).

Az oynanan atlarda birleşik yüzde iki yılda da aynı yöne kayıyordu: az koşmuş, son koşusu kötü görünen ama ömür boyu kazanma oranı iyi atlar
eksik; çok bilinen antrenörün ve bu pist-mesafeyi çok koşmuş atlar fazla puan alıyordu. Etkenler 2025'te seçilip 2026'da sınanınca da
yüzdeler daha isabetli çıktı (t 3,4). Favorilerde etkisi yok denecek kadar az.
"""
import numpy as np

KATSAYI = {"nk_r": -.077, "son1": -.104, "gl_omur": .124, "u_ant": -.095, "u_zemmes_n": -.096, "kg_fark6": -.059}
SURPRIZ_EN_AZ = .08       # eski %9: aradaki dilim (2 yılda 623 at) %10,4 kazandı, piyasa %5,1 bekliyordu
GUNLUK = 5


def duzelt(g, qb):
    """g = tek koşunun atları, qb = birleşik yüzde. Dönüş: düzeltilmiş, toplamı 1 olan yüzde."""
    pm = g.pm.values / g.pm.sum()
    uzak = 1 / (1 + np.exp((np.log(pm) - np.log(.11)) / .35))          # piyasa payı küçüldükçe 1'e gider
    x = np.log(np.clip(qb, 1e-9, None))
    for c, b in KATSAYI.items():
        x = x + b * uzak * (g[c].rank(pct=True) - .5).fillna(0).values
    p = np.exp(x - x.max())
    return p / p.sum()


def gunun_surprizleri(d):
    """Günün bütün koşularından en çok GUNLUK at: piyasada 5+ sırada, birleşik en az %5 ve piyasanın 1,3 katı; birleşiğe göre sıralı (1..5, diğerleri 0).

    Mayıs 2025 - Aralık 2026 ileri test: 2.817 at, %12,7 kazandı (piyasa %7,1); günlerin %48'inde en az biri tuttu, en uzun kuru seri 7 gün.
    """
    a = (d.pm.groupby(d.rid).rank(ascending=False, method="min") >= 5) & (d.qb >= .05) & (d.qb >= 1.3 * d.pm)
    r = d.qb.where(a).groupby(d.tarih).rank(ascending=False, method="first")
    return r.where(r <= GUNLUK).fillna(0).astype(int)
