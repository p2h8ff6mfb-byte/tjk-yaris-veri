"""Atın kendi eski koşularından kilo ve takı okuması. Yalnız bilgi: modele, etikete ve sıraya girmez.

25 Aralık 2026 ölçümü: 237.754 koşu, her at kendi önceki 6 koşusuyla karşılaştırıldı. Kilo artışı kg başına hızı %0,127 düşürüyor,
kilo düşüşü %0,064 artırıyor. Bu farkın modele eklenmesi 2025 ve 2026 yürüyen testinde kazananı bulmayı iyileştirmedi (model kiloyu zaten kullanıyor).
Takı: iyi son koşudan sonra KG/DB/DS çıkan ya da SKG takılan 2.405 at piyasanın beklediğinden %18 fazla, kötü son koşudan sonra
KG/DB takılan 7.816 at %14 az kazandı. Parçalar aynı veriden seçildiği için gerçek etki daha küçük olabilir; tek başına kâr yok.
"""
import numpy as np

ARTIS, DUSUS = .00127, .00064      # kg başına süre payı
HIZ = 15.8                         # m/sn, ortalama yarış hızı


def _s(v, b=1):
    return f"{v:.{b}f}".replace(".", ",")


def kilo_sn(h, kilo, dist):
    """Bugünkü kilo, atın son 6 koşu ortalamasına göre (fark kg, süre etkisi sn; + kayıp). Geçmişi 3 koşudan azsa None."""
    k = h[h.kilo.notna() & h.order.notna()] if len(h) else h
    if len(k) < 3 or kilo is None or kilo != kilo:
        return None
    f = float(kilo) - k.kilo.tail(6).mean()
    return f, f * (ARTIS if f > 0 else DUSUS) * dist / HIZ


def kilo_notu(h, kilo, f, sn, saha):
    """(işaret, metin). saha = koşudaki atların süre etkisinin ortancası: herkes ağırlaştıysa kimse geri kalmış sayılmaz."""
    net = sn - saha
    if abs(f) < 1.5 and abs(net) < .12:
        return None
    m = f"kilo: son 6 ortalamasından {_s(abs(f))} kg {'fazla' if f > 0 else 'az'}, "
    m += f"rakiplerine göre yaklaşık {_s(abs(net), 2)} sn {'kayıp' if net > 0 else 'kazanç'}" if abs(net) >= .05 else "rakipleri de benzer, fark yok"
    k = h[h.kilo.notna() & h.order.notna()]
    benzer = k.kilo >= kilo - .25 if f > 0 else k.kilo <= kilo + .25
    say = lambda x: f"{int((x.order == 1).sum())}/{len(x)}"
    yon = "üstünde" if f > 0 else "altında"
    m += f"; bu kilo ve {yon} {say(k[benzer])}" if benzer.any() else f"; bu kadar {'ağır' if f > 0 else 'hafif'} hiç koşmadı"
    if benzer.any() and (~benzer).any():
        m += f", diğerlerinde {say(k[~benzer])}"
    return (-1 if net >= .12 else 1 if net <= -.12 else 0), m


def taki_notu(son1, takilan, cikan):
    """(işaret, metin): takı değişimi son koşunun iyi ya da kötü oluşuyla birlikte. son1 = son koşuda geçilen rakip payı."""
    if son1 is None or son1 != son1:
        return None
    t, c = set(takilan), set(cikan)
    iyi = [f"{x} çıktı" for x in ("KG", "DB", "DS") if x in c] + (["SKG takıldı"] if "SKG" in t else [])
    kotu = [f"{x} takıldı" for x in ("KG", "DB") if x in t]
    if iyi and not kotu and son1 >= .6:
        return 1, f"takı lehte: iyi koşudan sonra {', '.join(iyi)}"
    if kotu and not iyi and son1 < .4:
        return -1, f"takı aleyhte: kötü koşudan sonra {', '.join(kotu)}"
    return None


TAKILAR = ["KG", "SKG", "SK", "DB", "K", "DS", "GKR"]


def taki_gecmisi(h, bugun, takilan, cikan, en_cok=4):
    """Her takı parçası için atın kendi geçmişi: onunla ve onsuz koşu, birincilik, ilk üç. [(işaret, metin)]

    Bugün takılı ya da yeni çıkmış parçalar, değişenler önce. Yarıyor/yaramıyor: iki tarafta 5+ koşu, geçilen rakip payı farkı
    belirgin ve ilk üç oranı da aynı yönde 10 puan farklı. Hep takılı olan parça karşılaştırılamaz, yazılmaz.
    """
    k = h[h.order.notna()] if len(h) else h
    if not len(k):
        return []
    E = k["eq"].fillna("").astype(str).str.split()
    sira = [t for t in TAKILAR if t in set(takilan) | set(cikan)] + [t for t in TAKILAR if t in set(bugun) - set(takilan)]
    s = []
    for t in sira[:en_cok]:
        v = E.map(lambda x: t in x).astype(bool)
        a, b = k[v], k[~v]
        if not len(a) or not len(b):
            if t in takilan or t in cikan:
                s.append((0, f"{t}: ilk kez {'takıyor' if not len(a) else 'takısız'}"))
            continue
        c = lambda x: (len(x), int((x.order == 1).sum()), int((x.order <= 3).sum()))
        fark = a._rs.sum() / (len(a) + 2) - b._rs.sum() / (len(b) + 2)
        uc = (a.order <= 3).mean() - (b.order <= 3).mean()
        yon = int(np.sign(fark)) if min(len(a), len(b)) >= 5 and abs(fark) > .05 and fark * uc > 0 and abs(uc) >= .1 else 0
        m = "{} ile {} koşuda {} birincilik, {} ilk üç; onsuz {} koşuda {} birincilik, {} ilk üç".format(t, *c(a), *c(b))
        # renk bugünkü duruma göre: yarayan takı takılıysa ya da yaramayan çıktıysa yeşil
        s.append((yon * (1 if t in bugun else -1), m + {1: " → yarıyor", -1: " → yaramıyor", 0: ""}[yon]))
    return s


def saglamlik(p):
    """1. seçimin pist-mesafe, hız, antrenör puanlarından kaçı 67+. Geçmişte 0: %30, 1: %32, 2: %36, 3: %40 kazandı (11.806 koşu)."""
    return int(sum(p[k] >= 67 for k in ("Zemin + mesafe uyumu", "Hız / derece", "Antrenör")))
