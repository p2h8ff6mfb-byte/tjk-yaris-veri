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


def degerlendir(tahmin_klasoru: str, sayfalar_yolu: str, cikti_yolu: str, bugun: str = "9999") -> list:
    res = sonuclar(sayfalar_yolu)
    kayitli = set()
    if os.path.exists(cikti_yolu):
        for line in open(cikti_yolu, encoding="utf-8"):
            r = json.loads(line)
            kayitli.add((r["tarih"], r["hip"]))
    yeni = []
    for f in sorted(os.listdir(tahmin_klasoru)) if os.path.isdir(tahmin_klasoru) else []:
        tarih = f[:-5]
        if tarih >= bugun:          # gün bitmeden ölçme
            continue
        tah = json.load(open(os.path.join(tahmin_klasoru, f), encoding="utf-8")).get(tarih, {})
        for hip, kosular in tah.items():
            if (tarih, hip) in kayitli or (tarih, hip) not in res:
                continue
            say = dict(kosu=0, model_ilk=0, model_ilk3=0, piyasa_favori=0, piyasa_kosu=0, birlesik_ilk=0, gizli=0, gizli_kazandi=0, bomba=0, bomba_kazandi=0, gunun=0, gunun_kazandi=0)
            kosu_kaydi = []
            for kosu, k in kosular.items():
                kazanan = res[(tarih, hip)].get(kosu)
                if not kazanan or k.get("alindi_dk_kala", -1) <= 0:      # yalnız yarıştan önce alınmış tahmin sayılır
                    continue
                atlar = k["atlar"]
                say["kosu"] += 1
                gz = [a["no"] for a in atlar if a.get("etiket") == "GİZLİ"]
                say["gizli"] += len(gz)
                say["gizli_kazandi"] += any(z in kazanan for z in gz)
                bm = [a["no"] for a in atlar if a.get("etiket") == "BOMBA"]
                say["bomba"] += len(bm)
                say["bomba_kazandi"] += any(z in kazanan for z in bm)
                gs = [a["no"] for a in atlar if a.get("gunun")]
                say["gunun"] += len(gs)
                say["gunun_kazandi"] += sum(z in kazanan for z in gs)
                say["model_ilk"] += atlar[0]["no"] in kazanan
                say["model_ilk3"] += any(a["no"] in kazanan for a in atlar[:3])
                if all(a["piyasa"] is not None for a in atlar):
                    say["piyasa_kosu"] += 1
                    say["piyasa_favori"] += max(atlar, key=lambda a: a["piyasa"])["no"] in kazanan
                    say["birlesik_ilk"] += max(atlar, key=lambda a: a.get("birlesik") or 0)["no"] in kazanan
                sira = next((i for i, a in enumerate(atlar, 1) if a["no"] in kazanan), None)
                w = next((a for a in atlar if a["no"] in kazanan), None)
                et = w.get("etken") if w else None           # kazananı hangi etkenler gösteriyordu, hangileri göstermiyordu
                kosu_kaydi.append({"kosu": int(kosu), "kazanan": kazanan, "model_sira": sira,
                                   "iyi": sorted(et, key=et.get, reverse=True)[:3] if et else None,
                                   "kotu": sorted(et, key=et.get)[:3] if et else None})
            if say["kosu"]:
                yeni.append({"tarih": tarih, "hip": hip, **say, "kosular": kosu_kaydi})
    if yeni:
        with open(cikti_yolu, "a", encoding="utf-8") as s:
            for y in yeni:
                s.write(json.dumps(y, ensure_ascii=False) + "\n")
    return yeni


def ozet(cikti_yolu: str) -> str:
    if not os.path.exists(cikti_yolu):
        return "Henüz ölçülmüş gün yok."
    r = [json.loads(line) for line in open(cikti_yolu, encoding="utf-8")]
    r = [x for x in r if "kosular" in x]
    t = lambda k: sum(x[k] for x in r)
    if not r or not t("kosu"):
        return "Henüz ölçülmüş gün yok."
    n, pk = t("kosu"), t("piyasa_kosu")
    m = f"Yarıştan önce verilen {n} tahminin karşılaştırması: modelin 1. seçimi %{100*t('model_ilk')/n:.0f} kazandı, kazanan %{100*t('model_ilk3')/n:.0f} ilk 3'teydi."
    if pk:
        m += f" Piyasa favorisi %{100*t('piyasa_favori')/pk:.0f}, birleşik %{100*t('birlesik_ilk')/pk:.0f} ({pk} koşu)."
    gz = sum(x.get("gizli", 0) for x in r)
    if gz:
        m += f" GİZLİ işaretli {gz} attan {sum(x.get('gizli_kazandi', 0) for x in r)} tanesi kazandı."
    gs = sum(x.get("gunun", 0) for x in r)
    if gs:
        m += f" Günün sürprizi {gs} attan {sum(x.get('gunun_kazandi', 0) for x in r)} tanesi kazandı."
    bm = sum(x.get("bomba", 0) for x in r)
    if bm:
        m += f" BOMBA işaretli {bm} attan {sum(x.get('bomba_kazandi', 0) for x in r)} tanesi kazandı."
    sr = [k["model_sira"] for x in r for k in x["kosular"] if k["model_sira"]]
    return m + f" Kazananın ortalama model sırası {sum(sr)/len(sr):.1f}." if sr else m
