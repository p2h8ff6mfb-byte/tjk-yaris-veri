"""Hipodromların günlük yağışı -> data/hava.csv (Weather data by Open-Meteo.com, CC BY 4.0).

tjk-sistem'in hava dosyası 12 Ekim 2026'da kaldı; sonrası aynı kaynaktan ve aynı koordinatlardan tamamlanır. Bugün ve yarın tahmindir, sonraki çalışmada gerçekleşenle değişir.
"""
import csv
import os
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests

YER = {"istanbul": (40.99, 28.88), "izmir": (38.39, 27.14), "adana": (37.00, 35.40), "bursa": (40.21, 29.02), "ankara": (39.96, 32.74),
       "sanliurfa": (37.15, 38.80), "antalya": (36.92, 30.72), "elazig": (38.67, 39.20), "kocaeli": (40.76, 29.95), "diyarbakir": (37.92, 40.21)}
ILK = "2026-10-01"


def gunluk(o, adres, **p):
    r = o.get(adres, params=dict(p, daily="precipitation_sum", timezone="Europe/Istanbul"), timeout=30)
    r.raise_for_status()
    d = r.json()["daily"]
    return {t: v for t, v in zip(d["time"], d["precipitation_sum"]) if v is not None}


def main(yol):
    eski = {}
    if os.path.exists(yol):
        for r in csv.DictReader(open(yol, encoding="utf-8")):
            eski[(r["hipodrom"], r["tarih"])] = float(r["yagis_mm"])
    bugun = datetime.now(ZoneInfo("Europe/Istanbul")).date()
    o = requests.Session()
    for h, (la, lo) in YER.items():
        try:
            son = (bugun - timedelta(days=6)).isoformat()
            if (h, son) not in eski:
                v = [t for x, t in eski if x == h]
                for t, y in gunluk(o, "https://archive-api.open-meteo.com/v1/archive", latitude=la, longitude=lo, start_date=max(v) if v else ILK, end_date=son).items():
                    eski[(h, t)] = y
            for t, y in gunluk(o, "https://api.open-meteo.com/v1/forecast", latitude=la, longitude=lo, past_days=6, forecast_days=2).items():
                eski[(h, t)] = y
        except (requests.RequestException, KeyError) as e:
            print("hava alınamadı:", h, repr(e)[:120])
        time.sleep(.5)
    if eski:
        with open(yol, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["hipodrom", "tarih", "yagis_mm"])
            w.writerows((h, t, y) for (h, t), y in sorted(eski.items()))
    print("hava:", len(eski), "satır, son gün", max((t for _, t in eski), default=None))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/hava.csv")
