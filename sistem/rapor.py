"""TABLO.md: telefonda GitHub'da okunacak özet; ayrıntılı bülten resim olarak bağlanır."""
from .apranti import ad_yaz
from .ikili import deger_ikilileri
from .kupon import GECMIS, kac_at, kuponlar
from .tablo import HIP_AD, KOLON, yuzde

RESIM = "https://raw.githubusercontent.com/p2h8ff6mfb-byte/tjk-yaris-veri/tablo/"


def tablo_md(d, P, pay, guncelleme: str, ozet_metin: str, resimler: set) -> str:
    s = ["# Yarış tablosu", f"_Güncelleme: {guncelleme} (İstanbul). Üçüncü taraf kaynaklardan; resmî TJK verisi değildir._", "", f"**Ölçüm:** {ozet_metin}", ""]
    if d is None or not len(d):
        return "\n".join(s + ["Bugün için henüz program gelmedi. Bir sonraki çalışmada yeniden denenecek."])
    s += ["Model = bütün etkenlerin birleşik kazanma ihtimali, piyasaya bakmaz. Piyasa = AGF, yarışa yakınsa ganyan. Birleşik = ikisi birlikte. Piyasa sütunu yarışa 4 saat kala dolar; daha erken oranlar güvenilir değil.", "",
          "Etken ağırlıkları (modelin geçmişten öğrendiği): " + ", ".join(f"{a.lower()} %{pay.get(k, 0):.0f}" for a, k in sorted(KOLON, key=lambda x: -pay.get(x[1], 0))), ""]
    for tarih, x in d[d.gunun > 0].groupby("tarih"):
        s += [f"**Günün sürprizleri {tarih}** (geçmişte 8 attan 1'i kazandı, günlerin yarısında en az biri tuttu)", ""]
        s += [f"{r.gunun}. {HIP_AD.get(r.hip, r.hip)} {int(r.kosu)}. koşu · {int(r.no)} {r.at} · bizim {yuzde(r.qb)}, piyasa {yuzde(r.pm)}" for r in x.sort_values("gunun")[["gunun", "hip", "kosu", "no", "at", "qb", "pm"]].itertuples()] + [""]
    for (tarih, hip), x in d.groupby(["tarih", "hip"]):
        s += [f"## {tarih} · {HIP_AD.get(hip, hip)}", ""]
        ad = f"{tarih}_{hip}.png"
        if ad in resimler:
            s += [f"**[Detaylı bülteni aç (yakınlaştırılabilir resim)]({RESIM}{ad})**", "", f"[![bülten]({RESIM}{ad})]({RESIM}{ad})", ""]
        kp = kuponlar(x)
        if kp:
            s += ["**Altılı için ayak genişliği** (net koşuya az, belirsiz koşuya çok at)", "", "| Başlangıç | Kombinasyon | Ayaklar | Geçmişte tutma |", "|:--|--:|:--|--:|"]
            s += [f"| {b}. koşu | {n} | {' / '.join(','.join(map(str, a)) for a in ay)} | %{GECMIS[bu]} |" for b, bu, n, ay, _ in kp]
            s.append("")
        for kosu, g in x.groupby("kosu"):
            g = g.sort_values("q", ascending=False)
            r0 = g.iloc[0]
            ka, sans = kac_at(g)
            s += [f"**{int(kosu)}. Koşu · {r0.saat} · {int(r0.dist)} m {r0.pist} · {r0.tip}**", "", f"**{len(ka)} at yaz: {', '.join(map(str, ka))}** (kazananın içeride olma ihtimali {yuzde(sans)})", "",
                  "| Model | Piyasa | Birleşik | No | At | Jokey | Güçlü yanları | Dikkat |", "|--:|--:|--:|--:|:--|:--|:--|:--|"]
            for i, r in g.iterrows():
                iyi = sorted(((P.at[i, k], a) for a, k in KOLON if P.at[i, k] >= 75 and pay.get(k, 0) >= 2), reverse=True)[:3]
                at = r["at"] + (f" **{r.etiket}**" if r.etiket else "") + (f" _{r.sag}_" if r.sag else "") + "".join(f" _(önce {x})_" for x in getattr(r, "onceki", []))
                s.append(f"| {yuzde(r.q)} | {yuzde(r.pm)} | {yuzde(r.qb)} | {int(r.no)} | {at} | {ad_yaz(r)} | {', '.join(f'{a} {v:.0f}' for v, a in iyi)} | "
                         f"{'; '.join(([f'**{r.jnot}**'] if r.jnot else []) + [m for _, m in r['not'][:3] + r.ktnot])} |")
            ik = deger_ikilileri(g)
            if ik:
                s += ["", "Değer ikilisi (deneme, kanıtlanmış değil): " + ", ".join(f"{x['no'][0]}-{x['no'][1]} (%{100 * x['sans']:.0f})" for x in ik)]
            s.append("")
    return "\n".join(s)
