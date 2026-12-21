"""Yürüyen özellikler: yalnız o güne kadarki bilgiyi kullanır (sızıntı yok)."""
from collections import defaultdict

import numpy as np
import pandas as pd

KEYS = ["baba", "anneba", "bababa", "yet", "sahip", "ant", "jok", "at"]
FEATURES = ["dist", "pist_c", "hip_c", "krel", "hprel", "kgs", "ya", "neq", "last3", "baba_z", "bababa_z", "jok_z",
            "ant_z", "at_z", "sahip_z", "yet_z", "st_rel", "st_ic", "st_in"]


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["tarih", "hip", "kosu"], kind="stable").reset_index(drop=True)
    for c in ["dist", "kilo", "hp", "kgs"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["ya"] = df.yas.astype(str).str.extract(r"(\d+)")[0].astype(float)
    df["neq"] = df["eq"].fillna("").astype(str).str.split().str.len()
    df["krel"] = df.kilo - df.groupby("rid").kilo.transform("mean")
    df["hprel"] = df.hp - df.groupby("rid").hp.transform("mean")
    st = {k: defaultdict(lambda: [0, 0.0, 0.0]) for k in KEYS}
    hs = defaultdict(list)
    out = {f"{k}_z": np.zeros(len(df)) for k in KEYS}
    out.update({f"{k}_n": np.zeros(len(df)) for k in KEYS})
    out["last3"] = np.full(len(df), np.nan)
    for _, idx in df.groupby("tarih").indices.items():
        sub = df.iloc[idx]
        for i, row in zip(idx, sub.itertuples(index=False)):
            for k in KEYS:
                n, w, e = st[k][getattr(row, k)]
                out[f"{k}_n"][i] = n
                out[f"{k}_z"][i] = (w - e) / np.sqrt(n + 20)
            h = hs[row.at]
            if h:
                out["last3"][i] = np.mean(h[-3:])
        for row in sub.itertuples(index=False):
            for k in KEYS:
                s = st[k][getattr(row, k)]
                s[0] += 1
                s[1] += row.win
                s[2] += row.p
            hs[row.at].append(row.order if row.order == row.order else 9)
    for k, v in out.items():
        df[k] = v
    df["st"] = pd.to_numeric(df.start, errors="coerce")
    mx = df.groupby("rid").st.transform("max")
    df["st_rel"] = (df.st - 1) / (mx - 1)
    df["st_in"] = np.where(df.dist <= 1400, df.st_rel, np.nan)
    df["st_ic"] = ((df.st_rel <= .2) & (df.dist <= 1400)).astype(float)
    df["hip_c"] = df.hip.astype("category").cat.codes
    df["pist_c"] = (df.pist == "Çim").astype(int)
    return df
