"""Geçmiş yarış verisi: tjk-sistem sonuçlarından (2023-06 -> bugün) temiz tablo kurar."""
import glob
import gzip
import json
import os

import numpy as np
import pandas as pd


def build_history(src: str) -> pd.DataFrame:
    rows = []
    for f in sorted(glob.glob(os.path.join(src, "data/atyarisi/*.json.gz"))):
        try:
            d = json.load(gzip.open(f))
        except Exception:
            continue
        tar = d.get("tarih")
        for hid, rs in (d.get("sonuc") or {}).items():
            if hid == "karma":          # çok hipodromlu altılı grubu: aynı koşuların tekrarı
                continue
            for r in rs:
                if r.get("canceledRace"):
                    continue
                for h in r.get("horses") or []:
                    p = h.get("parents") or {}
                    g = lambda k: (p.get(k) or {}).get("name")
                    rows.append(dict(
                        tarih=tar, hip=hid, kosu=r.get("number"), dist=r.get("distance"), pist=r.get("raceCourseType"),
                        at=h.get("name"), order=h.get("order"), ganyan=h.get("ganyan"), kilo=h.get("weight"),
                        hp=h.get("handicap"), kgs=h.get("kgs"), eq=h.get("equipment"), baba=g("father"), anne=g("mother"),
                        anneba=g("fatherOfMother"), bababa=g("fatherOfFather"), yet=(h.get("breeder") or {}).get("name"),
                        sahip=(h.get("owner") or {}).get("name"), ant=(h.get("coach") or {}).get("shortName"),
                        jok=(h.get("jockey") or {}).get("name"), yas=h.get("age"), start=h.get("start")))
    df = pd.DataFrame(rows)
    df["order"] = pd.to_numeric(df["order"], errors="coerce")
    df["ganyan"] = pd.to_numeric(df["ganyan"], errors="coerce")
    df["kosu"] = df.kosu.astype(str)
    df["rid"] = df.tarih + "|" + df.hip + "|" + df.kosu
    df = df[df.ganyan >= 1.01].copy()
    df["inv"] = 1 / df.ganyan
    g = df.groupby("rid")
    df["n"] = g["at"].transform("size")
    df["ov"] = g["inv"].transform("sum")
    wins = g["order"].transform(lambda s: (s == 1).sum())
    df = df[(df.n >= 4) & df.ov.between(1.1, 2.2) & wins.between(1, 2)].copy()
    df["p"] = df.inv / df.ov
    df["win"] = (df.order == 1).astype(int)
    df["roi"] = np.where(df.win == 1, df.ganyan - 1, -1)
    return df.sort_values(["tarih", "hip", "kosu"], kind="stable").reset_index(drop=True)
