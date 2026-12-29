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


# --- Değer kuponu (27-28 Aralık 2026) ---------------------------------------------------------------------------------------------------
# Çok ayaklı havuzların ödemesi AGF'yi izliyor (ln ödeme = -ln AGF çarpımı, artık .3), biz ise AGF'nin hangi atta yanıldığını biraz biliyoruz.
# Tek ganyanda kesinti bu bilgiyi yiyor; ayaklar çarpıldıkça bilgi de çarpılıyor ama kesinti bir kez alınıyor.
# Sıralama ölçüsü: olasılık x (olasılık / AGF payı)^US. Model görmeden, gerçek ödemeler ve o günkü birim fiyatla, Ocak 2025 - 23 Aralık 2026, 5.925 çifte,
# 4 kombinasyon: üs 0 -> %37 tuttu, dönüş 0,96; üs 2 -> %30 tuttu, dönüş 1,23 (2025: 1,12; 2026 ilk yarı 1,27; ikinci yarı 1,31).
# Altılı (1.395 kupon, 300 kombinasyona kadar, üs 1,5): %9 tuttu, en uzun boş dizi 57. En büyük %3 ödeme kırpılarak hesaplandı.
# Beklenen dönüşe göre beşte birlik dilimler (0,92 / 1,12 / 1,30 / 1,56 / 2,27) gerçekte 0,96 / 1,17 / 1,31 / 1,53 / 1,45 döndü.
HAVUZ = {"ÇİFTE": .75, "6'LI GANYAN": .55}        # ödemenin AGF çarpımına oranı (ortanca)
# 29 Aralık: üs 2 sabit oranla birlikte çok uzak atlara kayıyordu (tutma ihtimali %3-10 olan kuponlar; canlıda 28-29 Aralık'ta 30'da 1). Üs 1'e indirildi ve
# taban kondu. Üs 1, ihtimal >= %30, değer >= 1,2, şehir başına en çok 3: 799 kupon, %39 tuttu, dönüş 1,24; yarıştan 10 dk önceki bilgiyle 158 kupon, %39, 1,90.
# Altılı yarıştan önceki bilgiyle kanıtlanmadı (205 kupon, dönüş 0,34-0,47): üs 0,5 ve en az %10 ihtimal.
CIFTE_US, CIFTE_BUTCE, ALTILI_US, ALTILI_BUTCE = 1.0, 4, .5, 300
EN_AZ = {"ÇİFTE": (.20, 1.0), "6'LI GANYAN": (.10, 1.0)}      # (tutma ihtimali, beklenen dönüş)
IYI = (.30, 1.2)


def _deger_ayak(g, us):
    """(skorlar, numaralar, olasılıklar, olasılık/AGF) büyükten küçüğe; AGF ya da birleşik olasılık eksikse None."""
    if "agf" not in g or not g.qb.notna().all() or not (g.agf > 0).all():
        return None
    p, a = g.qb / g.qb.sum(), g.agf / g.agf.sum()
    v = (p * (p / a.clip(lower=1e-4)) ** us).sort_values(ascending=False)
    return v.tolist(), g.no.loc[v.index].astype(int).tolist(), p.loc[v.index].tolist(), (p / a.clip(lower=1e-4)).loc[v.index].tolist()


def deger_kuponlari(x):
    """x: bir hipodromun bir günü. Dönüş: [{tur, ilk, ayak, n, sans}]; ilk = ilk koşu."""
    gr = {int(k): g for k, g in x.groupby("kosu")}
    r = []

    def ekle(tur, legs, us, butce):
        if legs[0] in gr and "dakika" in gr[legs[0]] and not 0 < gr[legs[0]].dakika.min() <= 240:      # AGF 4 saatten önce yanıltıcı; başlamış kupon yazılmaz
            return
        A = [_deger_ayak(gr[k], us) if k in gr else None for k in legs]
        if any(a is None for a in A):
            return
        n = ayaklar([a[0] for a in A], butce)
        r.append({"tur": tur, "ilk": legs[0], "ayak": [sorted(a[1][:m]) for a, m in zip(A, n)], "n": int(np.prod(n)), "sans": round(float(np.prod([sum(a[2][:m]) for a, m in zip(A, n)])), 4),
                  "deger": round(float(HAVUZ[tur] * np.prod([np.mean(a[3][:m]) for a, m in zip(A, n)])), 2)})      # 1 TL'nin beklenen dönüşü
        if r[-1]["sans"] < EN_AZ[tur][0] or r[-1]["deger"] < EN_AZ[tur][1]:
            r.pop()
    ks = sorted(gr)
    for k in ks[:-1]:
        ekle("ÇİFTE", [k, k + 1], CIFTE_US, CIFTE_BUTCE)
    for b in sorted({ks[0], ks[-1] - 5}) if len(ks) >= 6 else []:
        ekle("6'LI GANYAN", list(range(b, b + 6)), ALTILI_US, ALTILI_BUTCE)
    return r


def kupon_olc(tahmin_klasoru, src, cikti):
    """Kuponun ilk koşusundan önce kaydedilmiş değer kuponlarını gerçek ödemelerle karşılaştırır. Bedel ve dönüş TJK birim fiyatıyla."""
    import glob
    import json
    import os

    import pandas as pd
    fs = sorted(glob.glob(os.path.join(src, "data/odeme/*.csv.gz")))[-3:]
    if not fs:
        return
    O = pd.concat([pd.read_csv(f) for f in fs])
    ode, gun = {}, set()
    for r in O.itertuples():
        gun.add((r.tarih, r.hipodrom, int(r.kosu)))
        if r.tur in ("ÇİFTE", "6'LI GANYAN"):
            try:
                ode.setdefault((r.tarih, r.hipodrom, int(r.kosu), r.tur), []).append(([set(map(int, a.split(","))) for a in str(r.kombo).split("/")], float(str(r.tutar).replace(",", "."))))
            except ValueError:
                continue
    with open(cikti, "w", encoding="utf-8") as s:
        for f in sorted(os.listdir(tahmin_klasoru)):
            for tarih, hipler in json.load(open(os.path.join(tahmin_klasoru, f), encoding="utf-8")).items():
                for hip, kosular in hipler.items():
                    for k, v in kosular.items():
                        for q in v.get("kupon", []) if v.get("alindi_dk_kala", -1) > 0 else []:
                            son = int(k) + len(q["ayak"]) - 1
                            if (tarih, hip, son) not in gun:
                                continue
                            birim = 1.0 if q["tur"] == "ÇİFTE" or hip in ("sanliurfa", "elazig", "diyarbakir") else 1.25
                            don = max([t * np.prod([len(set(a) & b) for a, b in zip(q["ayak"], ks)]) for ks, t in ode.get((tarih, hip, son, q["tur"]), []) if len(ks) == len(q["ayak"])] or [0.0])
                            s.write(json.dumps({"tarih": tarih, "hip": hip, "ilk": int(k), "tur": q["tur"], "bedel": q["n"] * birim, "donus": round(float(don), 2)}, ensure_ascii=False) + "\n")


def kupon_ozet(yol):
    import json
    import os
    r = [json.loads(x) for x in open(yol, encoding="utf-8")] if os.path.exists(yol) else []
    m = []
    for t, ad in (("ÇİFTE", "Değer çiftesi"), ("6'LI GANYAN", "Değer altılısı")):
        y = [x for x in r if x["tur"] == t]
        if y:
            m.append(f"{ad}: {len(y)} kuponun {sum(x['donus'] > 0 for x in y)} tanesi tuttu, 100 TL'ye {100 * sum(x['donus'] for x in y) / sum(x['bedel'] for x in y):.0f} TL döndü.")
    return " ".join(m)
