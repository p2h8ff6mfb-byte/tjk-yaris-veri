"""Galop kayıtları: tjk-sistem (ana) + kendi arşivimizdeki GanyanMetrik at sayfaları (data/idman.csv.gz).

tjk-sistem'in galop kayıtları Eylül 2026'dan beri yarıya indi; aynı gün/at için iki kaynak %99,9 aynı dereceyi veriyor, eksikler ikinciden tamamlanır.
"""
import glob
import os
import re

import numpy as np
import pandas as pd

EK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "idman.csv.gz")
SUTUN = ["it", "hip", "at", "jokey", "pdur", "pist", "tur", "durum", "p400", "p600", "p800", "p1000"]


def _sn(x):
    m = re.match(r"^(?:(\d+)\.)?(\d{1,2})\.(\d{2})$", str(x).strip())
    return np.nan if not m else int(m[1] or 0) * 60 + int(m[2]) + int(m[3]) / 100


def satir(at, w):
    """GanyanMetrik idman satırı (başlık -> değer) -> ortak sütunlar; tarih okunamazsa None."""
    m = re.match(r"(\d\d)\.(\d\d)\.(\d{4})", w.get("Tarih", ""))
    if not m:
        return None
    tur, _, durum = (w.get("İdman") or "").partition(" ")
    pist, _, dur = (w.get("Pist") or "").partition(" ")
    return (f"{m[3]}-{m[2]}-{m[1]}", w.get("Hipodrom"), at.strip().upper(), w.get("İdman jokeyi"), dur or None, pist or "-", tur or None, durum or "-",
            _sn(w.get("400")), _sn(w.get("600")), _sn(w.get("800")), _sn(w.get("1000")))


def galop_oku(S, ek=None):
    G = pd.concat([pd.read_csv(f, low_memory=False) for f in sorted(glob.glob(S + "/galop/*.csv.gz"))], ignore_index=True).drop_duplicates()
    G["it"] = G["it"].astype(str)
    ek = EK if ek is None else ek
    if os.path.exists(ek):
        E = pd.read_csv(ek, low_memory=False)
        E = E[E["it"] >= G["it"].min()]
        var = set(zip(G["it"], G["at"]))
        G = pd.concat([G, E[[k not in var for k in zip(E["it"], E["at"])]]], ignore_index=True)
    return G
