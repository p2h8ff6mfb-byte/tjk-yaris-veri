"""Tek komut: geçmişi kur, etkenleri hesapla, modeli eğit, programdan tahmin üret, biten günleri ölç, TABLO.md ve bülten resmini yaz.

python -m sistem.calistir --src <tjk-sistem klasörü> --veri data --resim tablo_resim
"""
import argparse
import hashlib
import json
import os
import pickle
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from .bugun import kaydet_json, load_programs, tahmin_uret
from .firsat import firsat_olc, firsat_ozet, gp_olc, gp_ozet, gp_uygula, uygula, yer_uygula
from .gecmis import build_history
from .ikili import ikili_olc, ikili_ozet, plase_ikili_olc, plase_ikili_ozet
from .kupon import kupon_olc, kupon_ozet
from .olcum import degerlendir, ozet, sonuclar
from .rapor import tablo_md
from .tablo import html_yap, png_yap, zenginlestir


def birlestir(eski: dict, yeni: dict) -> dict:
    """Başlamış koşunun yarıştan önceki tahmini korunur; sonradan üretilen tahmin onun yerine geçmez."""
    for hip, kosular in eski.items():
        for kosu, k in kosular.items():
            y = yeni.get(hip, {}).get(kosu)
            if y is None or (y["alindi_dk_kala"] <= 0 < k.get("alindi_dk_kala", -1)):
                yeni.setdefault(hip, {})[kosu] = k
    return yeni


def dusen_etiketler(eski: dict, sub) -> list:
    """Bugün daha önce etiket almış ama şimdi o etiketi taşımayan atlar: etiket sessizce silinmesin."""
    r = []
    for hip, kosu, no, et in zip(sub.hip, sub.kosu, sub.no, sub.etiket):
        k = eski.get(hip, {}).get(str(kosu), {})
        a = next((a for a in k.get("atlar", []) if a["no"] == int(no)), {})
        r.append([e for e in dict.fromkeys(a.get("onceki", []) + [a.get("etiket", "")]) if e and e not in (et, "GİZLİ")])      # GİZLİ 26 Aralık'ta kaldırıldı
    return r


def makine_al(yol: str, hist, saat: int | None = None):
    """Geçmiş ve kod değişmediyse saklanan modeli kullan; değiştiyse None (yeniden eğitilir).

    Eğitim 40 dakika sürüyor: 09-22 arasında yalnız geçmiş yenilendiyse liste gecikmesin diye son model kullanılır
    (etkenler yine güncel geçmişten hesaplanır), eğitim geceye kalır. Kod değiştiyse her saatte eğitilir."""
    saat = datetime.now(ZoneInfo("Europe/Istanbul")).hour if saat is None else saat
    kod = hashlib.md5(b"".join(open(os.path.join(os.path.dirname(__file__), f), "rb").read()
                               for f in ("gecmis.py", "ozellik.py", "ozellik_ek.py", "ozellik_hiz.py", "ozellik_ag.py", "sinir.py", "dizi.py", "eski.py", "idman.py", "model.py"))).hexdigest()
    son = hist.tail(3000)
    imza = (kod, len(hist), hist.tarih.max(), int(hist.order.notna().sum()), float(son.ganyan.sum()))
    try:
        with open(yol, "rb") as f:
            eski, mk = pickle.load(f)
        return (mk if eski == imza or (eski[0] == kod and 9 <= saat < 22) else None), imza
    except Exception:
        return None, imza


def kurul_al(yol, imza):
    """Aynı kodla, daha eski günlerde eğitilmiş en çok iki model."""
    try:
        with open(yol + ".onceki", "rb") as f:
            return [m for i, m in pickle.load(f) if i[0] == imza[0] and i[2] < imza[2]][-2:]
    except Exception:
        return []


def kurula_ekle(yol):
    """Yeni model yazılmadan önce eskisini kurula taşır; gün başına bir model, en çok iki."""
    try:
        with open(yol, "rb") as f:
            imza, mk = pickle.load(f)
    except Exception:
        return
    try:
        with open(yol + ".onceki", "rb") as f:
            k = pickle.load(f)
    except Exception:
        k = []
    k = [x for x in k if x[0][0] == imza[0] and x[0][2] != imza[2]] + [(imza, mk)]
    with open(yol + ".onceki", "wb") as f:
        pickle.dump(sorted(k, key=lambda x: x[0][2])[-2:], f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--veri", default="data")
    ap.add_argument("--cikti", default="TABLO.md")
    ap.add_argument("--resim", default="tablo_resim")
    ap.add_argument("--model", help="eğitilmiş modelin saklanacağı dosya")
    ap.add_argument("--gun", help="yalnız bu tarih (deneme için)")
    a = ap.parse_args()
    simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
    bugun = a.gun or simdi.strftime("%Y-%m-%d")
    sayfalar = os.path.join(a.veri, "yaristayiz-pages.jsonl")
    klasor = os.path.join(a.veri, "tahmin")
    os.makedirs(klasor, exist_ok=True)
    os.makedirs(a.resim, exist_ok=True)
    olcum_yolu = os.path.join(a.veri, "olcum.jsonl")
    print("ölçülen yeni gün-hipodrom:", len(degerlendir(klasor, sayfalar, olcum_yolu, bugun)))
    ikili_yolu = os.path.join(a.veri, "ikili-olcum.jsonl")
    ikili_olc(klasor, a.src, ikili_yolu)
    kupon_yolu = os.path.join(a.veri, "kupon-olcum.jsonl")
    kupon_olc(klasor, a.src, kupon_yolu)
    metin, zaman = " ".join([ozet(olcum_yolu), ikili_ozet(ikili_yolu), kupon_ozet(kupon_yolu)]), simdi.strftime("%d.%m.%Y %H:%M")
    hist = build_history(a.src, os.path.join(a.veri, "gecmis"))
    print("geçmiş:", len(hist), "at kaydı,", hist.rid.nunique(), "koşu,", hist.tarih.min(), "->", hist.tarih.max())
    son120 = pd.date_range(end=hist.tarih.max(), periods=120).strftime("%Y-%m-%d")
    bos = [g for g in son120 if g not in set(hist.tarih)]
    if bos:      # 1-21 Ekim 2026 iki ay fark edilmedi; bir daha sessiz kalmasın
        print("UYARI: geçmişte hiç koşusu olmayan günler:", ", ".join(bos))
    firsat_yolu = os.path.join(a.veri, "firsat-olcum.jsonl")
    biten = dict(list(hist[hist.tarih >= "2026-12-29"].groupby(["tarih", "hip"])))
    firsat_olc(klasor, biten, firsat_yolu)
    gp_yolu = os.path.join(a.veri, "gp-olcum.jsonl")
    pi_yolu = os.path.join(a.veri, "plase-ikili-olcum.jsonl")
    plase_ikili_olc(klasor, a.src, pi_yolu)
    gp_olc(klasor, a.src, biten, gp_yolu)
    metin = " ".join(f"{metin} {gp_ozet(gp_yolu)} {plase_ikili_ozet(pi_yolu)} {firsat_ozet(firsat_yolu)}".split())
    programlar = load_programs(sayfalar)
    bitmis = set() if a.gun else {d for d, _ in sonuclar(sayfalar) if d < bugun}
    tarihler = {a.gun} if a.gun else {d for d, _ in programlar if d >= bugun and d not in bitmis}
    hazir, imza = makine_al(a.model, hist[hist.tarih < min(tarihler)]) if a.model and tarihler else (None, None)
    print("model:", "saklanan kullanılıyor" if hazir else "yeniden eğitiliyor")
    if imza and not hazir:
        kurula_ekle(a.model)
    r = tahmin_uret(hist, a.src, programlar, tarihler, hazir, os.path.join(os.path.dirname(a.model), "anlatim.pkl") if a.model else None,
                    kurul_al(a.model, imza) if imza else ())
    if r is None:
        print("bugün/gelecek için program bulunamadı")
        open(a.cikti, "w", encoding="utf-8").write(tablo_md(None, None, None, zaman, metin, set()))
        return
    d, P, K, gec, mk = r
    if a.model and not hazir and imza and d.tarih.min() == min(tarihler):
        mk.oos = None
        os.makedirs(os.path.dirname(a.model) or ".", exist_ok=True)
        with open(a.model, "wb") as f:
            pickle.dump((imza, mk), f)
    print("etken çarpanları:", {k: round(float(v), 2) for k, v in mk.w.items()})
    print("düzeltme katı:", mk.kb.round(3).to_dict())
    print("ikinci modelin payı:", round(mk.kd, 2), "sinir ağının payı:", round(mk.kn, 2))
    print("etki payları:", {k: round(v, 1) for k, v in sorted(mk.pay.items(), key=lambda x: -x[1])})
    d = zenginlestir(d, P, gec, a.src)
    oku = lambda t: json.load(open(os.path.join(klasor, f"{t}.json"), encoding="utf-8")).get(t, {}) if os.path.exists(os.path.join(klasor, f"{t}.json")) else {}
    d["onceki"], d["firsat"], d["yer"], d["gp"] = [[] for _ in range(len(d))], None, None, None
    for tarih in d.tarih.unique():
        m = d.tarih == tarih
        d.loc[m, "firsat"] = pd.Series(uygula(d[m].assign(qb=d.qf[m]), oku(tarih), simdi.strftime("%H:%M")), index=d.index[m], dtype=object)
        d.loc[m, "gp"] = pd.Series(gp_uygula(d[m], oku(tarih), simdi.strftime("%H:%M")), index=d.index[m], dtype=object)
        d.loc[m, "yer"] = pd.Series(yer_uygula(d[m].assign(qb=d.qf[m]), oku(tarih), simdi.strftime("%H:%M")), index=d.index[m], dtype=object)
        d.loc[m, "onceki"] = pd.Series(dusen_etiketler(oku(tarih), d[m]), index=d.index[m], dtype=object)
    resimler = set()
    for tarih in sorted(d.tarih.unique()):
        sub = d[d.tarih == tarih]
        yol = os.path.join(klasor, f"{tarih}.json")
        eski = oku(tarih)
        yeni = kaydet_json(sub, yol, P)
        json.dump({tarih: birlestir(eski, yeni[tarih])}, open(yol, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
        print("tahmin yazıldı:", tarih, sub.groupby("hip").kosu.nunique().to_dict())
        for hip in sub.hip.unique():
            ad = f"{tarih}_{hip}.png"
            try:
                png_yap(html_yap(d, P, mk.pay, tarih, hip, zaman, metin), os.path.join(a.resim, ad))
                resimler.add(ad)
            except Exception as h:          # resim çizilemezse tablo yine yazılsın
                print("resim yapılamadı:", ad, repr(h)[:300])
    open(a.cikti, "w", encoding="utf-8").write(tablo_md(d, P, mk.pay, zaman, metin, resimler))


if __name__ == "__main__":
    main()
