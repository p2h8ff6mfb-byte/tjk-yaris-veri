"""Geçmiş tahminleri sonuçlarla karşılaştırır (data/olcum.jsonl)."""
import json
import os
import re


def sonuclar(sayfalar_yolu: str) -> dict:
    """(tarih, hip) -> {koşu_indeksi: kazanan numaralar}; yalnız bitiş sırası olan gün sayfaları."""
    out = {}
    for line in open(sayfalar_yolu, encoding="utf-8"):
        r = json.loads(line)
        m = re.search(r"tarih=(20\d\d-\d\d-\d\d)&yer=([a-z]+)$", r["source_url"])
        if not m:
            continue
        if not r.get("runner_rows") and r.get("tables"):
            from tjk.yaristayiz_archive import runner_rows
            r["runner_rows"] = runner_rows(r["tables"])
        if not r.get("runner_rows"):
            continue
        yar = {}
        for x in r["runner_rows"]:
            if x.get("finish") == 1 and "no" in x:
                yar.setdefault(str(x["race_index"]), []).append(x["no"])
        if yar:
            out[(m.group(1), m.group(2))] = yar
    return out


def degerlendir(tahmin_klasoru: str, sayfalar_yolu: str, cikti_yolu: str) -> list:
    res = sonuclar(sayfalar_yolu)
    kayitli = set()
    if os.path.exists(cikti_yolu):
        for line in open(cikti_yolu, encoding="utf-8"):
            r = json.loads(line)
            kayitli.add((r["tarih"], r["hip"]))
    yeni = []
    for f in sorted(os.listdir(tahmin_klasoru)) if os.path.isdir(tahmin_klasoru) else []:
        tarih = f[:-5]
        tah = json.load(open(os.path.join(tahmin_klasoru, f), encoding="utf-8")).get(tarih, {})
        for hip, kosular in tah.items():
            if (tarih, hip) in kayitli or (tarih, hip) not in res:
                continue
            n = m1 = m3 = p1 = 0
            for kosu, k in kosular.items():
                kazanan = res[(tarih, hip)].get(kosu)
                if not kazanan:
                    continue
                n += 1
                atlar = k["atlar"]
                m1 += atlar[0]["no"] in kazanan
                m3 += any(a["no"] in kazanan for a in atlar[:3])
                pi = [a for a in atlar if a["piyasa"] is not None]
                if pi:
                    p1 += max(pi, key=lambda a: a["piyasa"])["no"] in kazanan
            if n:
                yeni.append({"tarih": tarih, "hip": hip, "kosu": n, "model_ilk": m1, "model_ilk3": m3, "piyasa_favori": p1})
    if yeni:
        with open(cikti_yolu, "a", encoding="utf-8") as s:
            for y in yeni:
                s.write(json.dumps(y, ensure_ascii=False) + "\n")
    return yeni


def ozet(cikti_yolu: str) -> str:
    if not os.path.exists(cikti_yolu):
        return "Henüz ölçülmüş gün yok."
    n = m1 = m3 = pf = 0
    for line in open(cikti_yolu, encoding="utf-8"):
        r = json.loads(line)
        n += r["kosu"]; m1 += r["model_ilk"]; m3 += r["model_ilk3"]; pf += r["piyasa_favori"]
    if not n:
        return "Henüz ölçülmüş gün yok."
    return (f"Ölçülen {n} koşu: model 1. seçim %{100*m1/n:.0f}, kazanan ilk 3'te %{100*m3/n:.0f}, "
            f"piyasa favorisi %{100*pf/n:.0f} (piyasa verisi olmayan koşular favori sayısına girmez).")
