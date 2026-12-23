"""Eski yarış sonuçları (yaristayiz.com gün sayfaları; üçüncü taraf, resmî TJK verisi değil).

python scripts/gecmis_cek.py 2022-01-01 2022-12-31 data/gecmis   -> aylık CSV.gz
O gün yarış olan şehirler sayfanın kendi bağlantılarından okunur; istekler arası 1,5 sn.
"""
import csv
import gzip
import os
import re
import sys
import time
from datetime import date, timedelta

import requests
from bs4 import BeautifulSoup

from tjk.yaristayiz_archive import BASE, USER_AGENT

ALAN = ["tarih", "hip", "kosu", "saat", "baslik", "hava", "sira", "at", "st", "jokey", "sahip_ant", "hnd", "ganyan", "agf", "derece", "fark"]
HIP = re.compile(r"tarih=(\d{4}-\d\d-\d\d)&(?:amp;)?yer=([a-z]+)$")
KOSU = re.compile(r"\n(\d{1,2})\n\.\s*Koşu\n(\d\d:\d\d)\n(.*?)\nNo / At İsmi", re.S)


def coz(html, tarih, hip):
    sp = BeautifulSoup(html, "html.parser")
    yazi = sp.get_text("\n", strip=True)
    basliklar = [(int(m[1]), m[2], "|".join(m[3].split("\n"))) for m in KOSU.finditer(yazi)]
    hava = re.search(r"Tüm\nYarışlar\n(?:.*?\d\d:\d\d\n)+(.*?)\n1\n\.\s*Koşu", yazi, re.S)
    hava = "|".join(hava[1].split("\n"))[:160] if hava else ""
    tablolar = []
    for t in sp.find_all("table"):
        s = [[c.get_text("|", strip=True) for c in tr.find_all(["th", "td"])] for tr in t.find_all("tr")]
        s = [x for x in s if x]
        if len(s) > 1 and any("At İsmi" in c for c in s[0]):
            tablolar.append(s[1:])
    if len(tablolar) != len(basliklar):
        print("UYARI başlık/tablo sayısı farklı:", tarih, hip, len(basliklar), len(tablolar), flush=True)
        if len(tablolar) > len(basliklar) or not tablolar:
            return []
    out = []
    for (k, saat, b), t in zip(basliklar, tablolar):
        for r in t:
            r = (r + [""] * 10)[:10]
            out.append([tarih, hip, k, saat, b, hava] + r)
    return out


def cek(oturum, url):
    for deneme in range(4):
        try:
            r = oturum.get(url, timeout=30, headers={"User-Agent": USER_AGENT})
            time.sleep(1.5)
            if r.status_code == 200:
                return r.text
            print("durum", r.status_code, url, flush=True)
            if r.status_code in (403, 429):
                time.sleep(60)
        except requests.RequestException as h:
            print("hata", url, repr(h)[:120], flush=True)
        time.sleep(10)
    return None


def main(bas, son, klasor):
    os.makedirs(klasor, exist_ok=True)
    o, g, bit, ay = requests.Session(), date.fromisoformat(bas), date.fromisoformat(son), {}
    ust = 0
    while g <= bit:
        t = g.isoformat()
        g += timedelta(days=1)
        ilk = cek(o, f"{BASE}/at-yarisi-sonuclari?tarih={t}")
        if ilk is None:
            ust += 1
            if ust >= 5:
                print("site cevap vermiyor, duruldu", t)
                break
            continue
        ust = 0
        hipler = sorted({m[2] for a in BeautifulSoup(ilk, "html.parser").find_all("a", href=True) if (m := HIP.search(a["href"])) and m[1] == t})
        for h in hipler:
            s = cek(o, f"{BASE}/at-yarisi-sonuclari?tarih={t}&yer={h}")
            r = coz(s, t, h) if s else []
            ay.setdefault(t[:7], []).extend(r)
        if g.day in (1, 11, 21) or g > bit:
            print(t, hipler, sum(map(len, ay.values())), flush=True)
    for a, r in ay.items():
        if r:
            with gzip.open(os.path.join(klasor, a + ".csv.gz"), "wt", encoding="utf-8", newline="") as f:
                csv.writer(f).writerows([ALAN] + r)


if __name__ == "__main__":
    main(*sys.argv[1:4])
