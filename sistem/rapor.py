"""TABLO.md: telefonda GitHub'da okunacak sade tablo."""
from datetime import datetime
from zoneinfo import ZoneInfo

HIP_AD = {"istanbul": "İstanbul", "ankara": "Ankara", "izmir": "İzmir", "bursa": "Bursa", "adana": "Adana",
          "antalya": "Antalya", "kocaeli": "Kocaeli", "sanliurfa": "Şanlıurfa", "diyarbakir": "Diyarbakır", "elazig": "Elazığ"}


def tablo_md(veri: dict, ozet_metin: str) -> str:
    simdi = datetime.now(ZoneInfo("Europe/Istanbul")).strftime("%d.%m.%Y %H:%M")
    s = [f"# Yarış tablosu", f"_Güncelleme: {simdi} (İstanbul). Üçüncü taraf kaynaklardan; resmî TJK verisi değildir._", "",
         f"**Ölçüm:** {ozet_metin}", "",
         "Model = geçmiş veriden (orijin, jokey, antrenör, kilo, kulvar, atın geçmişi) hesaplanan kazanma olasılığı, piyasaya bakmaz. "
         "Piyasa = AGF veya bahse yakınsa ganyan. Bahis tavsiyesi değildir; geçmişte düz bahis getirisi negatiftir.", ""]
    for tarih in sorted(veri):
        for hip, kosular in veri[tarih].items():
            s += [f"## {tarih} · {HIP_AD.get(hip, hip)}", ""]
            for kosu in sorted(kosular, key=int):
                k = kosular[kosu]
                s += [f"**{kosu}. Koşu · {k['saat']} · {k['mesafe']} m {k['pist']}**", "",
                      "| Model | Piyasa | No | Kulvar | At | Jokey |", "|--:|--:|--:|--:|:--|:--|"]
                for a in k["atlar"]:
                    pm = "" if a["piyasa"] is None else f"%{100 * a['piyasa']:.0f}"
                    s.append(f"| %{100 * a['model']:.0f} | {pm} | {a['no']} | {a['kulvar'] or ''} | {a['at']} | {a['jokey'] or ''} |")
                s.append("")
    return "\n".join(s)
