"""Bugün koşacak atların herkese açık GanyanMetrik sayfasındaki idman tablosunu data/idman.csv.gz dosyasına ekler.

Yalnız üyelik istemeyen at sayfaları okunur; at başına günde bir istek, istekler arası 3 sn.
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import requests

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from sistem.idman import SUTUN, satir  # noqa: E402
from tjk.ganyanmetrik_archive import BASE, USER_AGENT, fetch_profile, parse_result_day  # noqa: E402
from tjk.ganyanmetrik_bulletin import discover_day_urls  # noqa: E402

sade = lambda s: re.sub(r"\s*\([A-Z]{2,4}\)$", "", str(s)).strip().upper()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--veri", default="data")
    ap.add_argument("--en-cok", type=int, default=260)
    a = ap.parse_args()
    gun = datetime.now(ZoneInfo("Europe/Istanbul")).strftime("%Y-%m-%d")
    durum_yolu, cikti = os.path.join(a.veri, "idman-durum.json"), os.path.join(a.veri, "idman.csv.gz")
    durum = json.load(open(durum_yolu, encoding="utf-8")) if os.path.exists(durum_yolu) else {"url": {}, "gun": {}}
    if not durum["url"]:                      # bilinen at sayfaları (eski arşivden)
        yol = os.path.join(a.veri, "ganyanmetrik-results-workouts.jsonl")
        for l in open(yol, encoding="utf-8") if os.path.exists(yol) else []:
            d = json.loads(l)
            durum["url"][sade(d["horse_name"])] = d["source_url"]
    o, bugun, hatalar = requests.Session(), {}, []
    for u in discover_day_urls(gun, o):
        try:
            r = o.get(u, timeout=20, headers={"User-Agent": USER_AGENT})
            time.sleep(3)
            if r.status_code != 200:
                continue
            for h in parse_result_day(r.text, u)["horses"]:
                bugun[h["horse_profile_url"].rstrip("/")] = sade(h["horse_name"])
        except requests.RequestException as h:
            hatalar.append(repr(h)[:120])
    print("gün sayfalarında at bağlantısı:", len(bugun))
    durum["url"].update({ad: u for u, ad in bugun.items() if ad})
    adlar = set(bugun.values())
    for f in ("yaristayiz-pages.jsonl",):     # program: bugün koşacak atların adları
        yol = os.path.join(a.veri, f)
        if os.path.exists(yol):
            sys.path.insert(0, ".")
            from sistem.bugun import load_programs, program_rows
            for (t, h), rec in load_programs(yol).items():
                if t == gun:
                    adlar |= {sade(x) for x in program_rows(rec, t, h)["at"]}
    is_ = [ad for ad in sorted(adlar) if ad in durum["url"] and durum["gun"].get(ad) != gun][:a.en_cok]
    yeni = []
    for ad in is_:
        try:
            p = fetch_profile(durum["url"][ad], o)
        except requests.RequestException as h:
            hatalar.append(f"{ad}: {repr(h)[:100]}")
            if sum("429" in x or "403" in x for x in hatalar) >= 3:
                print("site sınır koydu, duruldu")
                break
            continue
        durum["gun"][ad] = gun
        yeni += [s for t in p["tables"] if t["kind"] == "workouts" for w in t["rows"] if (s := satir(ad, w)) and s[0] >= "2026-01-01"]
    E = pd.read_csv(cikti, low_memory=False) if os.path.exists(cikti) else pd.DataFrame(columns=SUTUN)
    once = len(E)
    if yeni:
        E = pd.concat([E, pd.DataFrame(yeni, columns=SUTUN)], ignore_index=True)
        E = E.drop_duplicates(["it", "at", "hip", "p400", "p600", "p800", "p1000"]).sort_values(["it", "at"], kind="stable")
        E.to_csv(cikti, index=False)
    json.dump(durum, open(durum_yolu, "w", encoding="utf-8"), ensure_ascii=False, sort_keys=True, indent=0)
    print(json.dumps({"gun": gun, "koşacak at": len(adlar), "sayfası bilinen": sum(x in durum["url"] for x in adlar), "çekilen": len(is_), "eklenen idman": len(E) - once,
                      "en yeni": str(E["it"].max()) if len(E) else None, "hatalar": hatalar[:5]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
