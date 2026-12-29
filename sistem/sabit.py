"""Sabit ihtimalli ganyan oranı (tjk-sistem data/piyasa, tip 1001): ana piyasa kaynağı.

27 Aralık 2026 ölçümü (24 Ekim - 23 Aralık, 950+ koşu, her at için o ana kadar yayınlanmış son oran): sabit oranla kurulan birleşik liste
yarışa 1 saat kala AGF'li listeden (t 2,8), son dakikada kapanış ganyanlı listeden (t 3,2) daha isabetli. Oran yarıştan saatlerce önce var ve
aynı sahibin iki atını ayrı ayrı fiyatlıyor. İkisi birlikte (%70 sabit, %30 AGF) tek başına sabitten daha kararlı.
"""
import os

import numpy as np
import pandas as pd

US = 1.15        # sabit oranda sürpriz atlara fazla pay düşüyor; üs bunu düzeltir
PAY = .70
BAS_DK = 420     # 7 saatten erkeni ölçülmedi


def oku(src: str, tarihler, tip: int = 1001) -> pd.DataFrame:
    """tarih, hip, kosu, no, t (dakika), oran — gün içinde değiştikçe yazılmış satırlar."""
    r = []
    for g in tarihler:
        try:
            d = pd.read_csv(os.path.join(src, "data", "piyasa", f"{g}.csv.gz"), dtype={"no": str})
        except (OSError, ValueError, pd.errors.EmptyDataError):
            continue
        d = d[(d.tip == tip) & d.no.str.fullmatch(r"\d+").fillna(False)]
        r.append(pd.DataFrame({"tarih": g, "hip": d.hipodrom, "kosu": d.kosu.astype(int), "no": d.no.astype(int),
                               "t": d.saat.str[:2].astype(int) * 60 + d.saat.str[3:5].astype(int), "oran": pd.to_numeric(d.oran, errors="coerce")}))
    return pd.concat(r, ignore_index=True) if r else pd.DataFrame(columns=["tarih", "hip", "kosu", "no", "t", "oran"])


def ekle(t: pd.DataFrame, P: pd.DataFrame) -> pd.Series:
    """Programdaki her at için, koşu saatinden önce yayınlanmış son sabit oran (yoksa NaN)."""
    if not len(P):
        return pd.Series(np.nan, index=t.index)
    k = ["tarih", "hip", "kosu", "no"]
    x = t[k].astype({"kosu": int, "no": int}).assign(bas=t.saat.str[:2].astype(int) * 60 + t.saat.str[3:5].astype(int))
    m = P.merge(x, on=k)
    m = m[m.t <= m.bas].sort_values("t", kind="stable").groupby(k).oran.last().rename("oran").reset_index()
    return pd.Series(x.merge(m, on=k, how="left").oran.values, index=t.index)


def birlestir(g: pd.DataFrame, diger: pd.Series) -> pd.Series | None:
    """Tek koşunun piyasa payı. diger = AGF payı (yoksa NaN). Bir atın bile sabit oranı yoksa None."""
    if "sabit" not in g or not (g.sabit > 1.01).all() or g.dakika.min() > BAS_DK:
        return None
    v = (1 / g.sabit) ** US
    if diger.notna().all() and (diger > 0).all():
        v = (v / v.sum()) ** PAY * (diger / diger.sum()) ** (1 - PAY)
    return v / v.sum()
