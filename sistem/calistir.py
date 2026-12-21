"""Tek komut: geçmişi kur, bugünün programından tahmin üret, dünü ölç, TABLO.md yaz.

python -m sistem.calistir --src <tjk-sistem klasörü> --veri data
"""
import argparse
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from .bugun import kaydet_json, load_programs, tahmin_uret
from .gecmis import build_history
from .olcum import degerlendir, ozet, sonuclar
from .rapor import tablo_md


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--veri", default="data")
    ap.add_argument("--cikti", default="TABLO.md")
    a = ap.parse_args()
    bugun = datetime.now(ZoneInfo("Europe/Istanbul")).strftime("%Y-%m-%d")
    sayfalar = os.path.join(a.veri, "yaristayiz-pages.jsonl")
    tah_klasor = os.path.join(a.veri, "tahmin")
    os.makedirs(tah_klasor, exist_ok=True)
    hist = build_history(a.src)
    print("geçmiş:", len(hist), "at,", hist.tarih.min(), "->", hist.tarih.max())
    programlar = load_programs(sayfalar)
    sonuc_var = {d for d, _ in sonuclar(sayfalar)}
    tarihler = {d for d, _ in programlar if d >= bugun and d not in sonuc_var}
    te = tahmin_uret(hist, programlar, tarihler)
    veri = {}
    if len(te):
        for tarih in sorted(te.tarih.unique()):
            sub = te[te.tarih == tarih]
            gecici = os.path.join(tah_klasor, f"{tarih}.json")
            veri.update(kaydet_json(sub, gecici))
            print("tahmin yazıldı:", tarih, sub.groupby("hip").kosu.nunique().to_dict())
    else:
        print("bugün/gelecek için program bulunamadı")
    yeni = degerlendir(tah_klasor, sayfalar, os.path.join(a.veri, "olcum.jsonl"))
    print("ölçülen yeni gün-hipodrom:", len(yeni))
    # TABLO.md: dosyadaki en güncel (bugün ve sonrası) tahminler
    for f in sorted(os.listdir(tah_klasor)):
        if f[:-5] >= bugun and f[:-5] not in veri:
            veri.update(json.load(open(os.path.join(tah_klasor, f), encoding="utf-8")))
    open(a.cikti, "w", encoding="utf-8").write(tablo_md({d: v for d, v in veri.items() if d >= bugun},
                                                         ozet(os.path.join(a.veri, "olcum.jsonl"))))


if __name__ == "__main__":
    main()
