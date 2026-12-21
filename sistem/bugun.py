"""Günün programı (yaristayiz.com) + geçmiş veri -> model olasılıkları."""
import json
import re
import warnings
from datetime import datetime

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from .ozellik import FEATURES, add_features

warnings.filterwarnings("ignore")
AYLAR = {"Ocak": 1, "Şubat": 2, "Mart": 3, "Nisan": 4, "Mayıs": 5, "Haziran": 6, "Temmuz": 7, "Ağustos": 8,
         "Eylül": 9, "Ekim": 10, "Kasım": 11, "Aralık": 12}
_TARIH = re.compile(r"(\d{1,2}) (%s) (20\d\d)" % "|".join(AYLAR))
_BASLIK = re.compile(r"(\d+)\n\.Koşu\n(\d\d:\d\d)\n([^\n]*)\n₺[\d.]+\n([^\n]*)\n(\d{3,4}) (Kum|Çim|Sentetik)")
_TAKI = re.compile(r"^[A-ZÇĞİÖŞÜ]{1,4}$")


def program_date(text: str):
    m = _TARIH.search(text)
    return f"{m.group(3)}-{AYLAR[m.group(2)]:02d}-{int(m.group(1)):02d}" if m else None


def load_programs(path: str) -> dict:
    """(tarih, hipodrom) -> en güncel program kaydı (yaristayiz ön sayfaları, ?yer=...)."""
    best = {}
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        m = re.fullmatch(r"https://yaristayiz\.com/\?yer=([a-z]+)", r["source_url"])
        if not m:
            continue
        if not r.get("runner_rows") and r.get("tables"):      # eski kayıtlar: satırları tablolardan türet
            from tjk.yaristayiz_archive import runner_rows
            r["runner_rows"] = runner_rows(r["tables"])
        if not r.get("runner_rows"):
            continue
        d = program_date(r["visible_text"])
        if d:
            best[(d, m.group(1))] = r          # dosya zaman sırasında: sonuncusu kalır
    return best


def program_rows(rec: dict, tarih: str, hip: str) -> pd.DataFrame:
    heads = {int(k): (t, d, pist) for k, t, c, g, d, pist in
             [(m[0], m[1], m[2], m[3], int(m[4]), m[5]) for m in _BASLIK.findall(rec["visible_text"])]}
    captured = datetime.fromisoformat(rec["captured_at"])
    rows = []
    for x in rec["runner_rows"]:
        k = x["race_index"]
        if k not in heads or "no" not in x:
            continue
        saat, dist, pist = heads[k]
        eq = []
        for tok in (x.get("after_age_text") or "").split():
            if _TAKI.match(tok):
                eq.append(tok)
            else:
                break
        hh, mm = map(int, saat.split(":"))
        kalan = (datetime.fromisoformat(f"{tarih}T{hh:02d}:{mm:02d}:00+03:00") - captured).total_seconds() / 60
        rows.append(dict(tarih=tarih, hip=hip, kosu=str(k), saat=saat, dist=dist, pist=pist, at=x["name"].upper(), no=x["no"],
                         start=x.get("kulvar"), jok=x.get("jockey"), kilo=x.get("weight_kg"), hp=x.get("handicap"),
                         kgs=x.get("kgs"), eq=" ".join(eq), sahip_p=x.get("owner"), ant_p=x.get("trainer"),
                         yas=(x.get("age_sex_color") or "")[:2], agf=x.get("agf_pct"), ganyan_canli=x.get("ganyan"),
                         dakika=kalan))
    return pd.DataFrame(rows)


def market(g: pd.DataFrame) -> pd.Series:
    """Piyasa payı: bahse 60 dk kala ganyan, uzaktaysa AGF. Aynı AGF'li (ekürü) atlar bir birim sayılır."""
    use_g = g.dakika.min() <= 60 and g.ganyan_canli.notna().all() and (g.ganyan_canli > 1.01).all()
    raw = 1 / g.ganyan_canli if use_g else g.agf
    if raw.isna().all():
        return pd.Series(np.nan, index=g.index)
    dup = g.assign(r=raw).duplicated(["r"], keep="first") & g.assign(r=raw).r.notna()
    return raw / raw[~dup].sum()


def tahmin_uret(hist: pd.DataFrame, programs: dict, tarihler=None) -> pd.DataFrame:
    last = hist.sort_values("tarih").groupby("at").tail(1).set_index("at")
    ant_bilinen = set(hist.ant.dropna().unique())
    out = []
    for (tarih, hip), rec in sorted(programs.items()):
        if tarihler and tarih not in tarihler:
            continue
        t = program_rows(rec, tarih, hip)
        if t.empty:
            continue
        for c in ["baba", "anne", "anneba", "bababa", "yet", "sahip", "ant"]:
            t[c] = t["at"].map(last[c]) if c in last else np.nan
        t["ant"] = np.where(t.ant_p.isin(ant_bilinen), t.ant_p, t.ant)
        t["hp"] = t.hp.fillna(t["at"].map(last["hp"]))
        t["pm"] = t.groupby("kosu", group_keys=False).apply(market)
        t["order"] = np.nan
        t["win"] = 0
        t["p"] = t.pm.fillna(1 / t.groupby("kosu")["at"].transform("size"))
        t["rid"] = t.tarih + "|" + t.hip + "|" + t.kosu
        out.append(t)
    if not out:
        return pd.DataFrame()
    today = pd.concat(out, ignore_index=True)
    first = today.tarih.min()
    df = pd.concat([hist[hist.tarih < first], today], ignore_index=True)
    df = add_features(df)
    tr = df[(df.tarih < first) & (df.tarih >= "2024-10-01")]
    te = df[df.tarih >= first].copy()
    model = HistGradientBoostingClassifier(max_iter=150, learning_rate=0.06, max_leaf_nodes=12, min_samples_leaf=100)
    model.fit(tr[FEATURES], tr.win)
    te["q"] = model.predict_proba(te[FEATURES])[:, 1]
    te["q"] = te.q / te.groupby("rid").q.transform("sum")
    return te


def kaydet_json(te: pd.DataFrame, yol: str):
    veri = {}
    for (tarih, hip, kosu), g in te.groupby(["tarih", "hip", "kosu"]):
        g = g.sort_values("q", ascending=False)
        veri.setdefault(tarih, {}).setdefault(hip, {})[kosu] = {
            "saat": g.saat.iloc[0], "mesafe": int(g.dist.iloc[0]), "pist": g.pist.iloc[0],
            "atlar": [{"no": int(r.no), "at": r.at, "kulvar": None if r.st != r.st else int(r.st), "jokey": r.jok,
                       "model": round(float(r.q), 4), "piyasa": None if r.pm != r.pm else round(float(r.pm), 4)}
                      for r in g.itertuples()]}
    json.dump(veri, open(yol, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return veri
