"""FIRSAT: sabit ihtimalli ganyan oranı, bizim verdiğimiz şansa göre fazla yüksek olan atlar (29 Aralık 2026).

Kural: birleşik şans >= %10 ve şans x sabit oran >= 1,10. Etiket ilk çıktığı anda oran ve saatiyle kaydedilir, sonra oran değişse de silinmez.
Ölçüm: model yalnız Eylül sonuna kadar eğitildi, 24 Ekim - 28 Aralık 2026, yarış yarış o anda yayında olan oranla:
  ilk açılan oranlar: 371 at, %20 kazandı, 100 TL'ye 127 TL (%90 aralık 103-153; ilk ay 125, ikinci 128)
  yarışa 1 saat kala : 287 at, 100 TL'ye 102 TL. Yani erken alınan oran önemli.
  aynı kural, modelin olasılıkları koşu içinde karıştırılınca: 82 TL. Favoriye oynamak: 62 TL. Bahis marjı yaklaşık %33.
Sonuç az sayıda kazanana dayanıyor (240 atta en büyük 5 ödeme çıkarılınca 104 TL): canlıda data/firsat-olcum.jsonl ile izlenir.
"""
import json
import os

SANS, DEGER, EN_GEC_DK = .10, 1.10, 5


def uygula(sub, eski: dict, saat: str) -> list:
    """Her at için {oran, saat, sans} ya da None. eski: bugünün daha önce kaydedilmiş listesi."""
    r = []
    for x in sub.itertuples():
        k = eski.get(x.hip, {}).get(str(x.kosu), {})
        f = next((a.get("firsat") for a in k.get("atlar", []) if a["no"] == int(x.no)), None)
        if not f and getattr(x, "sabitli", False) and x.qb == x.qb and x.dakika > EN_GEC_DK and x.qb >= SANS and x.qb * x.sabit >= DEGER:
            f = {"oran": round(float(x.sabit), 2), "saat": saat, "sans": round(float(x.qb), 4), "dk": round(float(x.dakika))}
        r.append(f or None)
    return r


def firsat_olc(tahmin_klasoru, biten, cikti):
    """biten: {(tarih, hip): sonuç satırları (kosu, no, order)}. Her FIRSAT atı bir satır; dönüş = kazandıysa etiketin çıktığı andaki oran."""
    with open(cikti, "w", encoding="utf-8") as s:
        for f in sorted(os.listdir(tahmin_klasoru)):
            with open(os.path.join(tahmin_klasoru, f), encoding="utf-8") as g:
                veri = json.load(g)
            for tarih, hipler in veri.items():
                for hip, kosular in hipler.items():
                    d = biten.get((tarih, hip))
                    if d is None:
                        continue
                    kaz = {(int(k), int(n)) for k, n, o in zip(d.kosu, d.no, d.order) if o == 1}
                    kosan, sonuclu = {(int(k), int(n)) for k, n, o in zip(d.kosu, d.no, d.order) if o == o}, {k for k, _ in kaz}
                    for k, v in kosular.items():
                        for a in v["atlar"]:
                            if a.get("firsat") and int(k) in sonuclu and (int(k), a["no"]) in kosan:
                                s.write(json.dumps({"tarih": tarih, "hip": hip, "kosu": int(k), "no": a["no"], "at": a["at"], **a["firsat"],
                                                    "donus": a["firsat"]["oran"] if (int(k), a["no"]) in kaz else 0.0}, ensure_ascii=False) + "\n")


def firsat_ozet(yol):
    r = [json.loads(x) for x in open(yol, encoding="utf-8")] if os.path.exists(yol) else []
    return f"FIRSAT: {len(r)} attan {sum(x['donus'] > 0 for x in r)} tanesi kazandı ({sum(x['sans'] for x in r):.1f} bekleniyordu), 100 TL'ye {100 * sum(x['donus'] for x in r) / len(r):.0f} TL döndü." if r else ""
