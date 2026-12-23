"""Apranti bilgisi: yalnız tabloda okunacak not. Modele, etiketlere ve kuponlara GİRMEZ.

İki not: yeni jokey olanın ilk 50 koşusu; jokeyliğe 20 veya daha az galibiyeti kalan apranti.
Test (23 Aralık 2026): "az kaldı" etkisi kanıtlanmadı, bu yüzden puan verilmiyor.

2023 öncesi galibiyetler veride yok. Toplam, kilo indiriminin düştüğü andan çıkarılıyor (yaklaşık):
05.05.2024 sonrası 80. galibiyette 4 -> 3 kg; öncesinde 50.'de 4 -> 3, 100.'de 3 -> 2 kg.
Jokeylik sınırı: Mayıs 2024'ten önce başlayanlar 150, sonrası 210 galibiyet.

Taban dosyası (apranti_taban.json) bir kez üretilir: python3 -m sistem.apranti <tjk-sistem yolu>
"""
import glob
import gzip
import json
import os
import sys

import pandas as pd

TABAN = os.path.join(os.path.dirname(__file__), "apranti_taban.json")
KURAL = "2024-05-06"
ILK_KOSU, SON_GALIBIYET = 50, 20


def _toplam(x):
    """x: bir binicinin sıralı binişleri (tarih, win, i=indirim kg). Dönüş: (toplam galibiyet, yaklaşık mı) ya da None."""
    def capa(z, kg, sinir, en_az=15):
        k = z.index[z.i >= kg]
        k = [b for a, b in zip(k[:-1], k[1:]) if b - a <= 60]        # tek başına duran hatalı kayıt sayılmaz
        if not k:
            return None
        k = max(k)
        if ((z.index > k) & z.i.between(kg - 1.5, kg - .5)).sum() < en_az:      # indirim gerçekten düşmüş mü
            return None
        return sinir - 1 + int(x.win[k:].sum())
    yeni, eski = x[x.tarih >= KURAL], x[(x.tarih >= "2023-06-01") & (x.tarih < KURAL)]
    for v in (capa(yeni, 4, 80), capa(eski, 3, 100), capa(eski, 4, 50)):
        if v is not None:
            return v, True
    ilk = x[x.i > 0].head(10)
    if x.tarih.iloc[0] >= "2023-06-01" and len(ilk) and ilk.i.max() >= 4:
        return int(x.win.sum()), False
    return None


def taban_uret(src):
    S = os.path.join(src, "data")
    T = pd.concat([pd.read_csv(f, low_memory=False) for f in sorted(glob.glob(S + "/temiz/*.gz"))])
    T = T[T.kosmadi.astype(str) != "True"].rename(columns={"hipodrom": "hip"})
    T["ap"] = T.apranti.astype(str).isin(["True", "1", "1.0"])
    T["win"] = (pd.to_numeric(T.sira, errors="coerce") == 1).astype(int)
    r = []
    for f in sorted(glob.glob(S + "/atyarisi/*.json.gz")):
        try:
            j = json.load(gzip.open(f))
        except Exception:
            continue
        for h, rs in (j.get("sonuc") or {}).items():
            for x in rs if h != "karma" else []:
                for a in x.get("horses") or []:
                    k = a.get("jockey") or {}
                    r.append((j["tarih"], h, x.get("number"), a.get("number"), k.get("name"), (k.get("jockeyLongName") or "").strip(), a.get("weightLoss")))
    D = pd.DataFrame(r, columns="tarih hip kosu no jok uzun i".split())
    D["i"] = pd.to_numeric(D.i, errors="coerce").fillna(0)
    uzun = D[D.jok.notna()].groupby("jok").uzun.agg(lambda s: s.value_counts().index[0])
    T["jokey"] = T.jokey.astype(str).str.strip()
    T["uzun"] = T.jokey.map(uzun)
    T = T.merge(D[["tarih", "hip", "kosu", "no", "i"]].drop_duplicates(["tarih", "hip", "kosu", "no"]), on=["tarih", "hip", "kosu", "no"], how="left")
    T = T.sort_values(["tarih", "hip", "kosu"], kind="stable")
    son, out = T.tarih.max(), {}
    for u, x in T.groupby("uzun"):
        x = x.reset_index(drop=True)
        if not x.ap.any() or x.ap.mean() < .02 or x.tarih.iloc[-1] < "2026-06-01":
            continue
        k = x.index[x.ap].max()
        # etiket galibiyet aldığı gün kalkıyor: aynı günün kalan binişleri de jokey sayılır; tek tük hatalı etiket elenir
        gun = x.tarih[k]
        mezun = len(x) - k - 1 >= 3 and bool(x.win[x.tarih == gun].any())
        if len(x) - k - 1 >= 3 and not mezun:
            continue
        t = _toplam(x)
        kayit = dict(adlar=sorted(x.jokey.unique()), sinir=150 if x.tarih.iloc[0] < KURAL else 210)
        if mezun:
            kayit.update(mezun=gun, binis=int((x.tarih > gun).sum()), galibiyet=int(x.win[x.tarih > gun].sum()))
        elif t:
            kayit.update(toplam=t[0], yaklasik=t[1])
        else:
            continue
        out[u] = kayit
    json.dump(dict(son=son, binici=out), open(TABAN, "w", encoding="utf-8"), ensure_ascii=False, indent=0, sort_keys=True)
    return out


def ad_yaz(r):
    """Tabloda görünen jokey adı: aprantinin başına AP konur."""
    ad = str(r.jok or "")
    return "AP " + ad if ad and getattr(r, "apr", False) in (True, 1) else ad


def apranti_notlari(d, gec, taban=None):
    """d'nin index'iyle metin serisi ('' = not yok)."""
    if taban is None:
        taban = json.load(open(TABAN, encoding="utf-8"))
    ad = {a: b for b in taban["binici"].values() for a in b["adlar"]}
    out = pd.Series("", index=d.index)
    yeni = gec[(gec.tarih > taban["son"]) & gec.jok.isin(ad) & gec.order.notna()]
    for jok, g in d[d.jok.isin(ad)].groupby("jok"):
        b = ad[jok]
        for tarih, gg in g.groupby("tarih"):
            y = yeni[yeni.jok.isin(b["adlar"]) & (yeni.tarih < tarih)]
            mezun, binis, gal = b.get("mezun"), b.get("binis", 0), b.get("galibiyet", 0)
            if not mezun:
                kalan = b["sinir"] - b["toplam"] - int((y.order == 1).sum())
                f = y[~y.apr.astype(bool)]
                if len(f) and kalan <= 8:                # taban yazıldıktan sonra jokey olmuş
                    mezun = f.tarih.min()
                    y = y[y.tarih > mezun]
                elif kalan <= SON_GALIBIYET and gg.apr.astype(bool).any():
                    out[gg.index] = f"APRANTİ: jokeyliğe {'yaklaşık ' if b['yaklasik'] else ''}{max(kalan, 1)} galibiyet kaldı"
            if mezun:
                binis, gal = binis + len(y), gal + int((y.order == 1).sum())
                for n, i in enumerate(gg.sort_values("saat").index, binis + 1):
                    if n <= ILK_KOSU:
                        out[i] = f"YENİ JOKEY ({mezun[8:]}.{mezun[5:7]}): jokey olarak {n}. koşusu, önceki {binis} koşuda {gal} galibiyet"
    return out


if __name__ == "__main__":
    for u, k in sorted(taban_uret(sys.argv[1]).items(), key=lambda z: (z[1].get("mezun", ""), z[1].get("toplam", 0))):
        print(u, k)
