"""Günün programı (yaristayiz.com) + geçmiş veri -> model olasılıkları."""
import json
import re
import warnings
from datetime import datetime

import numpy as np
import pandas as pd
from . import model
from .gecmis import hava_tablo
from . import anlatim
from .ikili import deger_ikilileri, plase_ikilileri
from .kupon import deger_kuponlari
from .ozellik import gunno, ozellik
from . import sabit
from .surpriz import duzelt

warnings.filterwarnings("ignore")
AYLAR = {"Ocak": 1, "Şubat": 2, "Mart": 3, "Nisan": 4, "Mayıs": 5, "Haziran": 6, "Temmuz": 7, "Ağustos": 8,
         "Eylül": 9, "Ekim": 10, "Kasım": 11, "Aralık": 12}
_TARIH = re.compile(r"(\d{1,2}) (%s) (20\d\d)" % "|".join(AYLAR))
_BASLIK = re.compile(r"(\d+)\n\.Koşu\n(\d\d:\d\d)\n(?:[^\n₺]+\n)?([^\n]*)\n₺[\d.]+\n([^\n]*)\n(\d{3,4}) (Kum|Çim|Sentetik)")
_TAKI = re.compile(r"^(KG|SK|DB|K|SKG|DS|GKR|ÖG|SGKR|YP|BB|TGK|OVA)$")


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


_JOK = re.compile(r"((?:[A-ZÇĞİÖŞÜ]+\.)+\s?[A-ZÇĞİÖŞÜ]+)")
_GRP = {"İ": "İngilizler", "A": "Araplar"}


def grup_adi(kisa: str) -> str:
    m = re.match(r"(\d)(\+?)\s*([İA])", kisa or "")
    return f"{m.group(1)}{' ve Yukarı' if m.group(2) else ' Yaşlı'} {_GRP[m.group(3)]}" if m else ""


def oyunlar(metin: str) -> dict:
    """{koşu: açık oyunlar kümesi}; her koşunun sonundaki "ÇİFTE, GANYAN, İKİLİ, PLASE" satırından."""
    r, k = {}, None
    satir = metin.split("\n")
    for i, x in enumerate(satir):
        if x.strip() == ".Koşu" and i and satir[i - 1].strip().isdigit():
            k = int(satir[i - 1])
        elif k and "GANYAN" in x and "," in x:
            r.setdefault(k, set()).update(re.sub(r"^\d+\.\s*|\s+bu koşudan.*$", "", o.strip()) for o in x.split(","))
    return r


def program_rows(rec: dict, tarih: str, hip: str) -> pd.DataFrame:
    heads = {int(m[0]): m[1:] for m in _BASLIK.findall(rec["visible_text"])}
    captured = datetime.fromisoformat(rec["captured_at"])
    oy = oyunlar(rec["visible_text"])
    rows = []
    eksik = sorted({x["race_index"] for x in rec["runner_rows"]} - set(heads))
    if eksik:
        print("UYARI başlığı okunamayan koşu:", tarih, hip, eksik)
    for x in rec["runner_rows"]:
        k = x["race_index"]
        if k not in heads or "no" not in x:
            continue
        saat, tip, grp, dist, pist = heads[k]
        metin = x.get("after_age_text") or ""
        eq = []
        for tok in metin.split():
            if not _TAKI.match(tok):
                break
            eq.append(tok)
        soy = re.match(r"(.+?) / (.+)$", metin[len(" ".join(eq)):].strip())
        ham = (x.get("raw") or {}).get("Jokey") or ""
        if "KOŞMAZ" in ham.upper():          # yarıştan çekilen at: tahmine girmez
            print("koşmaz:", tarih, hip, k, x["no"], x["name"])
            continue
        j = _JOK.search(ham)
        kg = re.search(r"(\d{2}(?:[.,]\d)?) Kg", ham)
        hh, mm = map(int, saat.split(":"))
        kalan = (datetime.fromisoformat(f"{tarih}T{hh:02d}:{mm:02d}:00+03:00") - captured).total_seconds() / 60
        rows.append(dict(plase_var="PLASE" in oy[k] if k in oy else None, pikili_var="PLASE İKİLİ" in oy[k] if k in oy else None, tarih=tarih, hip=hip, kosu=k, saat=saat, dist=float(dist), pist=pist, tip=tip, grp=grup_adi(grp),
                         at=x["name"].upper(), no=x["no"], start=x.get("kulvar"), jok=(j.group(1).replace(" ", "") if j else x.get("jockey")),
                         kilo=x.get("weight_kg") or (float(kg.group(1).replace(",", ".")) if kg else None), hp=x.get("handicap"),
                         kgs=x.get("kgs"), eq=" ".join(e for e in eq if e != "OVA"), sahip_p=x.get("owner"), ant=x.get("trainer"),
                         apr=bool(x.get("apprentice")), baba=soy.group(1).strip() if soy else None,
                         yas=x.get("age_sex_color") or "", agf=x.get("agf_pct"), ganyan_canli=x.get("ganyan"), dakika=kalan))
    return pd.DataFrame(rows)


AGF_EN_ERKEN_DK = 240


def market(g: pd.DataFrame) -> pd.Series:
    """AGF payı. Aynı AGF'li (ekürü) atlar bir birim sayılır.

    Yarışa 4 saatten çok varken AGF havuzunda çok az kupon var ve oranlar yanıltıcı (22 Aralık ölçümü): kullanılmaz."""
    raw = pd.to_numeric(g.agf, errors="coerce")
    if raw.isna().any() or (raw <= 0).any() or g.dakika.min() > AGF_EN_ERKEN_DK:
        return pd.Series(np.nan, index=g.index)
    return raw / raw[~raw.duplicated(keep="first")].sum()


def programi_tamamla(t: pd.DataFrame, hist: pd.DataFrame) -> pd.DataFrame:
    """Programda olmayan sabit bilgileri (anne, orijin, yetiştirici, sahip) atın geçmişinden getirir."""
    son = hist.sort_values("tarih").groupby("at").tail(1).set_index("at")
    for c in ["anne", "anneba", "bababa", "yet", "sahip"]:
        t[c] = t["at"].map(son[c])
    t["baba"] = t["at"].map(son.baba).fillna(t.baba)
    bb = hist.dropna(subset=["bababa"]).drop_duplicates("baba", keep="last").set_index("baba").bababa
    t["bababa"] = t.bababa.fillna(t.baba.map(bb))
    t["hp"] = pd.to_numeric(t.hp, errors="coerce").fillna(t["at"].map(son.hp))
    yakin = hist[hist.tarih >= "2025-06-01"].jok.dropna()
    bilinen = yakin.value_counts()

    def jokey(j):           # "S.M.SANSAR" -> geçmişteki "F.S.M.SANSAR"
        if not isinstance(j, str) or j in bilinen:
            return j
        ad = [b for b in bilinen.index if b.endswith("." + j)]
        return ad[0] if len(ad) == 1 else j
    t["jok"] = t.jok.map(jokey)
    t["ekuri"] = 0.0
    return t


def yuzdeler(mk, d):
    """Bir modelin yüzdeleri: q model, qb piyasayla birleşik, qa yalnız AGF ile birleşik."""
    s, l = model.grup(d.rid)
    r = pd.DataFrame({"q": model.sm(d.xg.values * mk.olcek, s, l), "qb": np.nan, "qa": np.nan}, index=d.index)
    for rid, g in d.groupby("rid"):
        if g.pm.notna().all() and (g.pm > 0).all():
            r.loc[g.index, "qb"] = duzelt(g, model.birlesik(g, np.log(g.pm / g.pm.sum()), mk.b_agf))
        if g.pa.notna().all() and (g.pa > 0).all():
            r.loc[g.index, "qa"] = model.birlesik(g, np.log(g.pa / g.pa.sum()), mk.b_agf)
    return r


def kurul_oyu(v, rid):
    """Son günlerin modelleri birlikte karar verir: yüzdelerin geometrik ortalaması. Her günün modeli başka tohumla eğitilir, tek eğitimin
    rastlantısı azalır. Üç üyeli kurul, 9.356 görülmemiş koşu (Temmuz 2025 - Aralık 2026): log +1,3 bin (t 2,4), üç yarıyılın üçünde artı;
    GANYAN kuralı 100 TL'ye 115 -> 120. 1. seçim %35,2 -> %35,4 (31 Aralık 2026)."""
    if len(v) == 1:
        return v[0]
    x = sum(np.log(a.clip(lower=1e-9)) for a in v) / len(v)
    p = np.exp(x - x.groupby(rid).transform("max"))
    return p / p.groupby(rid).transform("sum")


def tahmin_uret(hist: pd.DataFrame, src: str, programs: dict, tarihler=None, makine=None, anlatim_sakla=None, kurul=()):
    """Dönüş: (bugünün satırları, etken puanları, etken katkıları, özellikli geçmiş, makine)."""
    parca = []
    for (tarih, hip), rec in sorted(programs.items()):
        if tarihler is not None and tarih not in tarihler:
            continue
        t = program_rows(rec, tarih, hip)
        if len(t):
            parca.append(t)
    if not parca:
        return None
    t = programi_tamamla(pd.concat(parca, ignore_index=True), hist)
    t["rid"] = t.tarih + "|" + t.hip + "|" + t.kosu.astype(str)
    t["pm"] = t.groupby("rid", group_keys=False)[["dakika", "agf"]].apply(market)
    t["pa"] = t.pm          # yalnız AGF payı: GANYAN-PLASE kuralı bununla ölçüldü
    # yaristayiz'in "ganyan"ı da sabit ihtimalli oran (27 Aralık: 379 atta %98 aynı); sayfa yeniyse o, eksikse tjk-sistem kaydı
    canli = pd.to_numeric(t.ganyan_canli, errors="coerce")
    t["sabit"] = canli.where((canli > 1.01).groupby(t.rid).transform("all")).fillna(sabit.ekle(t, sabit.oku(src, sorted(t.tarih.unique()))))
    for tip, c in ((1100, "o3"), (1101, "o4")):         # sabit ihtimalli İlk 3 ve İlk 4 oranları
        t[c] = sabit.ekle(t, sabit.oku(src, sorted(t.tarih.unique()), tip))
    t["sabitli"] = False
    for _, g in t.groupby("rid"):
        v = sabit.birlestir(g, g.pm)
        if v is not None:
            t.loc[g.index, "pm"], t.loc[g.index, "sabitli"] = v, True
    print("sabit oranlı koşu:", t[t.sabitli].rid.nunique(), "/", t.rid.nunique())
    t["ganyan"], t["order"] = 2.0, np.nan
    for c in ["no", "start", "kilo", "hp", "kgs", "dist", "agf", "ganyan_canli", "pm", "pa", "order"]:
        t[c] = pd.to_numeric(t[c], errors="coerce").astype(float)
    hv = hava_tablo(src + "/data")          # bugünün yağışı (tahmin) + dünkü
    if hv is not None:
        t["yag2"] = t.merge(hv[["hip", "tarih", "yag2"]], on=["hip", "tarih"], how="left").yag2.values
        print("iki günlük yağış (mm):", t.groupby(["tarih", "hip"]).yag2.first().round(1).to_dict())
    ilk = t.tarih.min()
    tum = ozellik(pd.concat([hist[hist.tarih < ilk], t], ignore_index=True), src + "/data",
                  son=gunno(ilk) if makine else None)
    gec = tum[tum.tarih < ilk]
    mk = makine or model.Makine().fit(model.hazir(gec))
    d = tum[tum.tarih >= ilk].sort_values(["tarih", "rid", "no"], kind="stable").reset_index(drop=True)
    ham, d = d, mk.puan(d)
    oylar = [yuzdeler(mk, d)]
    for o in kurul:
        try:
            oylar.append(yuzdeler(o, o.puan(ham)))
        except Exception as h:
            print("UYARI: kuruldaki eski model kullanılamadı:", repr(h)[:200])
    print("kurul:", len(oylar), "model")
    for c in ("q", "qb", "qa"):
        d[c] = kurul_oyu([y[c] for y in oylar], d.rid)
    d["qf"] = d.qb          # bahis kuralları (FIRSAT, SAĞLAM FIRSAT) düzeltmesiz yüzdeyle ölçüldü
    try:
        an = anlatim.at_durumu(hist, anlatim.oku(src, anlatim_sakla), ilk)
        d["qb"] = anlatim.duzelt(d, d.qb, an)
        print("anlatım: geçmişi olan at", int(d["at"].isin(an.index).sum()), "/", len(d), "| değişen 1. seçim:",
              sum(g.qb.idxmax() != g.qf.idxmax() for _, g in d.groupby("rid") if g.qb.notna().all()))
    except Exception as h:          # anlatım kaynağı bozulursa liste yine çıksın
        print("UYARI: anlatım düzeltmesi yapılamadı:", repr(h)[:300])
    P, K = mk.alt_puan(d)
    return d, P, K, gec, mk


def kaydet_json(d: pd.DataFrame, yol: str, P=None):
    veri = {}
    yv = lambda v: None if v != v else round(float(v), 4)
    kup = {}
    for (tarih, hip), x in d.groupby(["tarih", "hip"]):
        for k in deger_kuponlari(x):
            kup.setdefault((tarih, hip, k["ilk"]), []).append({a: k[a] for a in ("tur", "ayak", "n", "sans", "deger")})
    for (tarih, hip, kosu), g in d.groupby(["tarih", "hip", "kosu"]):
        g = g.sort_values("q", ascending=False)
        veri.setdefault(tarih, {}).setdefault(hip, {})[str(kosu)] = {
            "saat": g.saat.iloc[0], "mesafe": int(g.dist.iloc[0]), "pist": g.pist.iloc[0],
            "alindi_dk_kala": round(float(g.dakika.iloc[0])), **({"sabit": 1} if "sabitli" in g and g.sabitli.iloc[0] else {}), "ikili": deger_ikilileri(g),
            **({"plase_ikili": pi} if (pi := plase_ikilileri(g)) else {}),
            **({"kupon": kup[(tarih, hip, int(kosu))]} if (tarih, hip, int(kosu)) in kup else {}),
            "atlar": [{"no": int(r.no), "at": r.at, "kulvar": None if r.start != r.start else int(r.start), "jokey": r.jok,
                       "model": yv(r.q), "piyasa": yv(r.pm), "birlesik": yv(r.qb),
                       **({"etiket": r.etiket} if getattr(r, "etiket", "") else {}),
                       **({"gunun": int(r.gunun)} if getattr(r, "gunun", 0) else {}),
                       **({"firsat": r.firsat} if isinstance(getattr(r, "firsat", None), dict) else {}),
                       **({"yer": r.yer} if isinstance(getattr(r, "yer", None), dict) else {}),
                       **({"gp": r.gp} if isinstance(getattr(r, "gp", None), dict) else {}),
                       **({"onceki": list(r.onceki)} if len(getattr(r, "onceki", [])) else {}),
                       **({"etken": {k: int(v) for k, v in P.loc[i].items()}} if P is not None else {})}
                      for i, r in zip(g.index, g.itertuples())]}
    json.dump(veri, open(yol, "w", encoding="utf-8"), ensure_ascii=False, indent=None if P is not None else 1, separators=(",", ":"))
    return veri
