"""Bülten: her at için ham bilgiler, etken puanları (0-100, 50 = yarışın ortalaması civarı) ve dikkat çeken ayrıntılar."""
import glob
import html
import os

import numpy as np
import pandas as pd

from .apranti import ad_yaz, apranti_notlari
from .idman import galop_oku
from .firsat import GP_GUCLU, GP_PAY
from .ikili import PI_GUCLU, plase_ikilileri
from .kupon import IYI, deger_kuponlari, kac_at
from .surpriz import SURPRIZ_EN_AZ, gunun_surprizleri
from .kilo_taki import kilo_notu, kilo_sn, saglamlik, taki_gecmisi, taki_notu
from .ozellik_ek import jokey_eslesir

HIP_AD = {"istanbul": "İstanbul", "ankara": "Ankara", "izmir": "İzmir", "bursa": "Bursa", "adana": "Adana", "antalya": "Antalya",
          "kocaeli": "Kocaeli", "sanliurfa": "Şanlıurfa", "diyarbakir": "Diyarbakır", "elazig": "Elazığ"}
KOLON = [("Güç", "Güç puanı (Elo)"), ("Hız", "Hız / derece"), ("Form", "Form (son koşular)"), ("Sınıf", "Handikap puanı / sınıf"),
         ("Jokey", "Jokey"), ("J+At", "Jokey + at"), ("Antr", "Antrenör"), ("Galop", "Galop"), ("Pist Mes", "Zemin + mesafe uyumu"),
         ("Şehir", "Şehir uyumu"), ("Kulvar", "Kulvar"), ("Stil", "Koşu stili (video)"), ("Kilo", "Kilo"), ("Takı", "Takı"),
         ("Rakip", "Aynı rakiplerle geçmiş"), ("Orijin", "Orijin"), ("Dinç", "Dinlenme / sıklık"), ("Yaş", "Yaş / cinsiyet")]


# 24 Aralık 2026 ölçümü (iki ayrı dönem, 10.679 koşu): birleşik %42-60 arası atlar yalnız %48 kazandı, %60 ve üstü %62-65.
BANKO_EN_AZ, BANKO_MODEL = .65, .55      # 26 Aralık 2026: 2025-2026 ileri testte 486 at, %71 kazandı (eski .60/.45: 822 at, %64)


def sure(sn):
    return "" if sn != sn or sn is None else f"{int(sn // 60)}.{int(sn % 60):02d}.{int(round(sn * 100)) % 100:02d}"


def galoplar(src):
    """Modelin gördüğü galopların aynısı: iki kaynak birlikte (idman.galop_oku)."""
    if not glob.glob(os.path.join(src, "data/galop/*.csv.gz")):
        return {}
    g = galop_oku(os.path.join(src, "data"))
    g["p400"] = pd.to_numeric(g.p400, errors="coerce")
    g = g[g.p400.notna()].drop_duplicates(["at", "it", "p400"]).sort_values("it", kind="stable")
    return {a: x for a, x in g.groupby("at")}


sade = lambda x: str(x).translate(str.maketrans("İıŞşĞğÜüÖöÇç", "IiSsGgUuOoCc")).lower()


def kisa_ad(j):
    p = str(j).split()
    return p[0][0] + "." + p[-1] if len(p) > 1 else str(j)


def taki_etkisi(h, eklenen, cikan):
    """Değişen her takı için atın kendi geçmişi: takılıyken ve takısızken galibiyet/koşu ve derece farkı. (işaret, metin)"""
    s = []
    for t, isaret in [(t, 1) for t in eklenen] + [(t, -1) for t in cikan]:
        v = h["eq"].fillna("").astype(str).str.split().map(lambda x: t in x)
        a, b = h[v], h[~v]
        ad = f"{t} {'takıldı' if isaret > 0 else 'çıktı'}"
        if len(a) < 3 or len(b) < 3:
            s.append((0, ad + (f": ilk kez {'takıyor' if isaret > 0 else 'takısız'}" if len(a if isaret > 0 else b) == 0 else ": geçmişi az")))
            continue
        k = lambda x: f"{int((x.order == 1).sum())}/{len(x)}"
        dh = a.hiz.mean() - b.hiz.mean()
        rs = a._rs.sum() / (len(a) + 2) - b._rs.sum() / (len(b) + 2)
        hz = f", derecesi {t} ile {'daha iyi' if dh > .5 else 'daha kötü'}" if abs(dh) > .5 else ""
        yon = isaret * np.sign(rs) if abs(rs) > .05 else 0
        s.append((yon * min(abs(rs), 1), f"{ad}: {t} ile {k(a)}, onsuz {k(b)} galibiyet{hz}"))
    return s


def zenginlestir(d, P, gec, src):
    """Tabloda görünen ham bilgiler + dikkat çeken ayrıntılar."""
    G = galoplar(src)
    H = {a: x for a, x in gec[gec["at"].isin(d["at"])].groupby("at")}
    J = {j: x for j, x in gec[gec.jok.isin(d.jok)].groupby("jok")}
    R = d.groupby("rid")
    sira = lambda c, buyuk=True: R[c].rank(ascending=not buyuk, method="min")
    ort1, hiz1, on1, kul1, kulson, gal1 = sira("hz_agirlik"), sira("hiz_en"), sira("v_on"), sira("kulvar_gen"), sira("kulvar_gen", False), sira("g_en")
    cogu = lambda m: m.groupby(d.rid).transform('mean') <= .5      # sahanın yarısından çoğu için geçerliyse ayrıntı değildir
    inen, cikan = (d.alan_deg <= -8), (d.alan_deg >= 8)
    inen, cikan = inen & cogu(inen), cikan & cogu(cikan)
    galyok = (d.g_n28 == 0) & cogu(d.g_n28 == 0)
    karisik = R.cin.transform(lambda s: (s > 0).any())
    d = d.copy()
    d['k_kanit'] = d['at'].map(lambda a: a in H and (H[a].st_r <= .5).sum() >= 3 and (H[a].st_r > .5).sum() >= 3)
    ksn = {i: kilo_sn(H[r["at"]], r.kilo, r.dist) for i, r in d.iterrows() if r["at"] in H}
    saha = pd.Series({i: v[1] for i, v in ksn.items() if v}, dtype=float).groupby(d.rid).median()
    out = []
    for i, r in d.iterrows():
        h = H.get(r["at"], gec.iloc[:0])
        son = h.iloc[-1] if len(h) else None
        f = lambda v: "0" if v != v or v > 9 else str(int(v))
        o = dict(son6_y="".join(f(v) for v in h.order.tail(6)) or "ilk")
        e = h[(h.hip == r.hip) & (h.pist == r.pist) & (h.dist == r.dist)].derece.min() if len(h) else np.nan
        e2 = h[(h.pist == r.pist) & (h.dist == r.dist)].derece.min() if len(h) else np.nan
        o["derece_y"] = sure(e) or (sure(e2) + "*" if e2 == e2 else "")
        jj = J.get(r.jok)
        l30 = jj.tail(30) if jj is not None else None
        o["j30"] = int((l30.order == 1).sum()) if l30 is not None else None
        o["j30n"] = len(l30) if l30 is not None else 0
        o["jac"] = None if r.j_ac_binis != r.j_ac_binis else int(r.j_ac_binis)
        ja = h[h.jok == r.jok]
        o["ja"] = f"{int((ja.order == 1).sum())}/{len(ja)}" if len(ja) else "ilk"
        t0 = pd.Timestamp(r.tarih)
        # kulvar geçmişi: sahanın iç yarısından / dış yarısından çıktığı koşular
        sr = h.st_r if len(h) else pd.Series(dtype=float)
        o["kul"] = [(int((h[m].order == 1).sum()), int((h[m].order <= 3).sum()), int(m.sum())) for m in (sr <= .5, sr > .5)] if len(h) else []
        g = G.get(r["at"])
        g = g[(pd.to_datetime(g["it"]) < t0) & (pd.to_datetime(g["it"]) >= t0 - pd.Timedelta(days=90))].tail(3) if g is not None else None
        o["gal"] = [(float(a), (t0 - pd.Timestamp(b)).days) for a, b in zip(g.p400, g["it"])] if g is not None else []
        o["galj"] = [(kisa_ad(j), jokey_eslesir(r.jok, j)) for j in g.jokey] if g is not None else []
        o["galy"] = sorted({str(y) for y in g.hip if sade(y) != r.hip}) if g is not None else []
        o["kd"] = None if r.kilo_deg != r.kilo_deg else float(r.kilo_deg)
        ne, oe = set(str(r["eq"] or "").split()), set(str(son["eq"] or "").split()) if son is not None and isinstance(son["eq"], str) else None
        o["tek"] = sorted(ne - oe) if oe is not None else []
        o["tcik"] = sorted(oe - ne) if oe is not None else []
        n = []          # (ağırlık, işaret, metin)
        ek = lambda k, s, m: n.append((k, s, m))
        # ortalama hız, tek iyi dereceden daha belirleyici (24 Aralık ölçümü)
        if ort1[i] == 1: ek(10, 1, "ortalama hızı sahanın en iyisi" + (", en iyi derecesi de" if hiz1[i] == 1 else ""))
        elif hiz1[i] == 1: ek(6, 1, "son 6 koşuda tek en iyi derece onun, ortalaması değil")
        if r.v_on_r > .25: ek(9 if on1[i] == 1 else 7, 1, "önde koşuyor" + (", tek kaçak" if on1[i] == 1 and r.v_acik > .15 else ""))
        if r.v_on_r < -.25: ek(5, -1, "hep geriden geliyor")
        if o["j30"] is not None and o["j30"] >= 7: ek(6, 1, f"jokey son 30'da {o['j30']} galibiyet")
        if o["j30n"] >= 30 and o["j30"] <= 1: ek(6, -1, f"jokey son 30'da {o['j30']} galibiyet")
        if r.jok_sehir > .04: ek(5, 1, "jokey bu şehirde başarılı")
        if r.jok_sehir < -.05: ek(6, -1, "jokey bu şehirde zayıf")
        if r.jok_fark > .3 and (o['j30'] or 0) >= 3: ek(6, 1, f"daha iyi jokeye geçti ({son.jok} yerine)")
        if r.jok_fark < -.3 and (o['j30'] or 0) <= 4: ek(6, -1, f"daha zayıf jokeye geçti ({son.jok} yerine)")
        if (ja.order == 1).sum() >= 2 and (ja.order == 1).mean() >= .2: ek(5, 1, f"bu jokeyle {len(ja)} koşuda {int((ja.order == 1).sum())} galibiyet")
        if r.g_3art == 1: ek(6, 1, "son 3 galobu hep yükseldi")
        if gal1[i] == 1 and r.g_en > .8: ek(5, 1, "yarışın en hızlı galobu")
        if r.g_kendi < -.6: ek(4, -1, "galopları kendi ortalamasının altında")
        if galyok[i] and len(h): ek(8, -1, "28 gündür galop kaydı yok (kaynakta eksik olabilir)")
        if r.gj_n >= 1: ek(5, 1, f"galoba yarış jokeyi bindi ({int(r.gj_n)} kez)" + (", onunla daha hızlı" if r.gj_fark > .12 else ", onunla daha yavaş" if r.gj_fark < -.12 else ""))
        if r.g_gelisim > .4: ek(5, 1, "galopları son koşusundan beri düzeldi")
        if r.g_gelisim < -.4: ek(5, -1, "galopları son koşusundan beri bozuldu")
        if r.k_kanit and r.k_egim > .08: ek(5, 1, f"{'iç' if r.st_r <= .5 else 'dış'} kulvardan daha başarılı")
        if r.k_kanit and r.k_egim < -.08: ek(5, -1, f"{'iç' if r.st_r <= .5 else 'dış'} kulvardan daha başarısız")
        if r.h2h_n >= 3 and r.h2h > .28: ek(7, 1, f"bu yarıştaki {int(r.h2h_n)} rakiple koştu, çoğunu geçti")
        if r.h2h_n >= 3 and r.h2h < -.28: ek(7, -1, f"bu yarıştaki {int(r.h2h_n)} rakiple koştu, çoğuna geçildi")
        if r.u_sehir_n >= 3 and r.u_sehir > .08: ek(5, 1, f"bu şehirde iyi koşuyor ({int(r.u_sehir_n)} koşu)")
        if r.u_sehir_n >= 3 and r.u_sehir < -.08: ek(6, -1, f"bu şehirde kötü ({int(r.u_sehir_n)} koşu)")
        if r.u_zemmes_n >= 3 and r.u_zemmes > .08: ek(4, 1, f"bu pist ve mesafede iyi ({int(r.u_zemmes_n)} koşu)")
        if kul1[i] == 1 and r.kulvar_gen > .012 and P.at[i, 'Kulvar'] >= 65: ek(5, 1, f"kulvar {int(r.start)} bu pistte avantajlı")
        if kulson[i] == 1 and r.kulvar_gen < -.012 and P.at[i, 'Kulvar'] <= 35: ek(5, -1, f"kulvar {int(r.start)} bu pistte dezavantajlı")
        if r.kg_ilk == 1: ek(4, 0, "ilk kez kapalı gözlük")
        if r.kilo_deg <= -3: ek(3, 1, f"kilosu {abs(r.kilo_deg):g} düştü")
        if r.kilo_deg >= 3: ek(3, -1, f"kilosu {r.kilo_deg:g} arttı")
        if inen[i]: ek(6, 1, "daha zayıf rakiplere iniyor")
        if cikan[i]: ek(6, -1, "daha güçlü rakiplere çıkıyor")
        if r.baba_mes > .035: ek(4, 1, "babasının tayları bu pist ve mesafede iyi")
        if r.ara >= 90 and len(h): ek(5, -1, f"{int(r.ara)} gün sonra koşuyor")
        if not len(h): ek(6, 0, "ilk koşusu")
        if r.cin == 0 and karisik[i]: ek(8 if r.dk_ks else 6, -1, "erkeklere karşı dişi" + (", kış ve ilkbaharda zayıf dönem" if r.dk_ks else ""))
        o["not"] = [(s, m) for _, s, m in sorted(n, key=lambda x: -x[0])[:4]]
        ks = ksn.get(i)
        o["ktnot"] = [x for x in (kilo_notu(h, r.kilo, *ks, saha[r.rid]) if ks else None, taki_notu(r.son1, o["tek"], o["tcik"])) if x]
        o["tgec"] = taki_gecmisi(h, sorted(ne), o["tek"], o["tcik"])
        out.append(o)
    b = pd.DataFrame(out, index=d.index)
    d = pd.concat([d, b], axis=1)
    d["jnot"] = apranti_notlari(d, gec)          # yalnız okumak için: modele, etikete ve kupona girmez
    d["msira"] = d.groupby("rid").q.rank(ascending=False, method="first")
    d["psira"] = d.groupby("rid").pm.rank(ascending=False, method="min")
    son = d.qb.fillna(d.q)
    ilk = son.groupby(d.rid).rank(ascending=False, method="first") == 1
    # SÜRPRİZ/DEĞER kuralı 2025'te seçildi, 2026'da sınandı (24 Aralık): SÜRPRİZ %13,7, DEĞER %23,7 kazandı
    ustun = d.qb >= 1.3 * d.pm
    d["gunun"] = gunun_surprizleri(d)
    d["etiket"] = np.select([(d.msira == 1) & (d.q >= BANKO_MODEL) & (son >= BANKO_EN_AZ) & (son == son.groupby(d.rid).transform("max")),
                             (d.psira >= 5) & (d.qb >= SURPRIZ_EN_AZ) & ustun, (d.psira < 5) & (d.qb >= .10) & ustun],
                            ["BANKO", "SÜRPRİZ", "DEĞER"], "")
    # Kimsenin oynamadığı ama birleşiğin piyasanın 1,5 katı şans verdiği at: 2025 ve 2026'da %6,7 kazandı (piyasa %3,7 bekliyordu).
    # Altılıda ek at olarak düşünülmeli, tek başına bahis değil.
    # Çok uzak atlar (piyasa %2 altı) birleşikte %5'e çıkamıyor; model %6+ diyorsa yine BOMBA: %3,9 kazandı, benzerleri %0,9 (2025 - Haziran 2026).
    uzak = (d.pm <= .02) & (d.q >= .06)
    for i in d.index[(d.etiket == "") & (((d.pm <= .05) & (d.qb >= .05) & (d.qb >= 1.5 * d.pm)) | uzak)]:
        d.at[i, "etiket"] = "BOMBA"
        d.at[i, "not"] = [(1, f"BOMBA: az oynanıyor (%{100 * d.at[i, 'pm']:.0f}) ama {'model' if uzak[i] else 'birleşik liste'} %{100 * d.at[i, 'q' if uzak[i] else 'qb']:.0f} şans veriyor")] + d.at[i, "not"][:3]
    # yalnız bilgi satırları: etiket, yüzde ve sıra bunlardan etkilenmez
    d["sag"] = ""
    for i in d.index[ilk]:
        d.at[i, "sag"] = f"1. seçim: {saglamlik(P.loc[i])}/3 sağlam"
    for i in d.index[d.etiket == "SÜRPRİZ"]:
        iz = [m for k, m in (("Kilo", "kilosu lehte"), ("Hız / derece", "hızı iyi")) if P.at[i, k] >= 67]
        d.at[i, "sag"] = " · ".join(iz)
    # modelin 1. seçimi, piyasanın favorisi değil ve DEĞER/SÜRPRİZ: 2025-2026'nın dört yarısında da en verimli grup (2.753 at, %26 kazandı, piyasa %16 bekliyordu)
    m1 = d.groupby("rid").q.rank(ascending=False, method="first") == 1
    for i in d.index[m1 & d.etiket.isin(["DEĞER", "SÜRPRİZ"]) & (d.groupby("rid").pm.rank(ascending=False, method="min") > 1)]:
        d.at[i, "sag"] = "★ " + (d.at[i, "sag"] or "bizim at")
    return d


CSS = """*{box-sizing:border-box}body{margin:0;background:#12181d;color:#e8edf0;font:15px/1.25 Inter,"DejaVu Sans",Arial,sans-serif;width:2360px;padding:26px}
h1{font-size:34px;margin:0 0 4px;color:#fff}.alt{color:#9fb0ba;margin-bottom:14px;font-size:16px}
.oz{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:20px}.k{background:#1b242b;padding:14px 18px;border-radius:6px;font-size:16px;line-height:1.5}.k b{color:#ffd479}
.k table{width:100%;border-collapse:collapse;background:none;color:inherit}.k td{border:0;padding:3px 6px;text-align:left;background:none!important}
.y{background:#0f6b5c;color:#fff;font-weight:700;font-size:19px;padding:9px 14px;margin-top:20px}
table.t{border-collapse:collapse;width:100%;background:#fff;color:#1b242b;font-variant-numeric:tabular-nums}
.t th{background:#2b3a44;color:#dfe8ec;font-size:13px;padding:6px 4px;font-weight:600}.t th i{display:block;font-style:normal;color:#8fd6c5;font-size:11px}
.t td{border-bottom:1px solid #dde4e8;padding:5px 5px;text-align:center;white-space:nowrap}.t tr:nth-child(even) td{background:#f4f7f8}
.t td.a{text-align:left;font-weight:700;font-size:16px}.a small{display:block;font-weight:400;color:#6d7c86;font-size:11.5px}
.t td.n{text-align:left;white-space:normal;font-size:13.5px;min-width:430px;line-height:1.3}.p{color:#0b7a4b}.m{color:#b3341f}.o{color:#5d6b75}
.t td.g1{background:#a9e3bd!important;font-weight:700}.t td.g2{background:#dcf4e3!important}.t td.r1{background:#f8d4cc!important}.t td.mod{font-weight:800;font-size:18px;background:#fff3cf!important}
.et{display:inline-block;border-radius:4px;padding:2px 6px;font-size:12px;font-weight:700;color:#fff}.BANKO{background:#0b7a4b}.DEĞER{background:#1f62b3}.SÜRPRİZ{background:#c2570c}.BOMBA{background:#b3203a}
.jn{display:table;margin:2px auto 0;border:1px solid #8a5a00;color:#8a5a00;border-radius:4px;padding:0 5px;font-size:11px;font-weight:700}.jm{color:#8a5a00}.es{color:#a3adb3}.tt{border-collapse:collapse;margin:0 auto;font-size:12.5px;width:auto}.tt th,.tt td{background:none!important;border:0!important;padding:1px 5px!important;white-space:nowrap;text-align:center;color:#4d5a61}.tt th{font-size:10.5px;font-weight:400;color:#8a959b}.tt td:first-child,.tt td:last-child{text-align:left}.tt .tp td{background:#a9e5bd!important;color:#0b4a27;font-weight:700}.tt .tm td{background:#f8cfc9!important;color:#8c1f12;font-weight:700}.tt .tb td{border-top:1px solid #b9c6cd!important}.sg{display:inline-block;margin-top:2px;background:#e3eef8;color:#1f4f86;border-radius:4px;padding:0 6px;font-size:11.5px;font-weight:700}.kt{font-size:12.5px;margin-top:2px;border-top:1px dotted #b9c6cd}
.alt2{display:block;color:#6d7c86;font-size:11px}.up{color:#0b7a4b;font-weight:700}.dn{color:#b3341f;font-weight:700}"""


def yuzde(v):
    return "" if v is None or v != v else f"%{100 * v:.0f}"


def html_yap(d, P, pay, tarih, hip, guncelleme, olcum=""):
    e = html.escape
    x = d[(d.tarih == tarih) & (d.hip == hip)]
    s = [f"<meta charset='utf-8'><style>{CSS}</style><h1>Dıgıdık bülten · {HIP_AD.get(hip, hip)} · {tarih[8:]}.{tarih[5:7]}.{tarih[:4]}</h1>",
         f"<div class='alt'>Güncelleme {guncelleme}. Üçüncü taraf verisi, resmî TJK verisi değildir. {e(olcum)}</div><div class='oz'><div class='k'>",
         "<b>Nasıl okunur?</b> Model = tüm etkenlerin birleşiminden kazanma ihtimali, piyasaya bakmaz. Piyasa = sabit oran + AGF. Birleşik = ikisi birlikte, üstüne koşu anlatımından küçük düzeltme (önden koşup dökülen at biraz yukarı, geriden gelen biraz aşağı). "
         "Etken puanları 0-100: 50 orta, yüksek iyi. Başlığın altındaki yüzde, o etkenin modeldeki etki payıdır, yani her etken aynı ağırlıkta değildir. "
         "Yeşil = koşunun en iyisi, kırmızı = zayıf. Derece yanında * = başka şehirde. Galop: son üç 400 m, eskiden yeniye, parantezde kaç gün önce, altında binen jokey; yarış jokeyi yeşil; soluk yazı 35 günden eski. Galop kaynağında eksik günler var, az galop her zaman az çalışma demek değildir. Kulvar: iç ve dış yarıdan galibiyet/koşu. <b>Takı:</b> 4/10 = 10 koşuda 4 kez ilk üç; yeşil satır bugün lehine, kırmızı aleyhine, renksiz belirsiz. Birlikte = bugünkü takıların tamamı aynı anda. "
         "<b>★</b> modelin 1. seçimi ama piyasanın favorisi değil ve DEĞER ya da SÜRPRİZ; geçmişte dörtte biri kazandı, piyasa altıda bir bekliyordu. "
         "<b>Günün sürprizleri:</b> bütün koşulardan en iyi 5 sürpriz adayı; geçmişte 8 attan 1'i kazandı, günlerin yarısında en az biri tuttu. "
         "<b>GANYAN-PLASE:</b> şansı AGF payından çok yüksek olan at, TJK ganyanı ve plasesi için; 2 yıllık testte plase %38, ganyan %21 tuttu. <b>PLASE İKİLİ:</b> iki at da ilk 3'e girerse tutar; testte 100'de 15'i tuttu, uzun boş seriler olur. <b>★</b> değeri en yüksek olanlar. <b>FIRSAT:</b> sabit ihtimalli oranı bizim şansımıza göre yüksek olan at; oran etiketin çıktığı saatteki oran. <b>SAĞLAM FIRSAT:</b> aynı şey, atın ilk 3'e ya da ilk 4'e girmesi için. <b>Değer çiftesi:</b> bu koşu ve sonraki; 4 kombinasyon, yalnız tutma ihtimali en az %20 olanlar yazılır. Özetteki yüzdeler oran geldiyse birleşik, gelmediyse model. <b>Kaç at yaz:</b> kazananın içeride olma ihtimali %75'i geçene kadar alınan atlar; parantezdeki yüzde o ihtimal. Geçmişte ortalama 4 atla kazananı %80 yakaladı. Etiketin altındaki soluk <i>önce</i> yazısı, bugün daha önce aldığı ama oranla düşen etikettir. "
         "Koyu etiketler: <b>BANKO</b> iki listede de 1., model en az %55 ve birleşik en az %65 (geçmişte 10'da 7'si kazandı, 3'ü kaybetti); <b>SÜRPRİZ</b> piyasada 5. veya gerisi, birleşikte en az %8 ve piyasanın 1,3 katı; <b>DEĞER</b> piyasada ilk 4'te, birleşikte en az %10 ve piyasanın 1,3 katı; <b>BOMBA</b> piyasa %5 altı, birleşik en az %5 ve piyasanın 1,5 katı (veya piyasa %2 altı, model en az %6). <b>YENİ JOKEY</b> (ilk 50 koşusu) ve <b>APRANTİ</b> (jokeyliğe 20 veya daha az galibiyet kaldı) yalnız bilgidir, puana girmez. Jokey adının başındaki <b>AP</b> = apranti.</div>",
         "<div class='k'><table>"]
    gs = d[(d.tarih == tarih) & (d.gunun > 0)].sort_values("gunun")
    if len(gs):
        s.append("<tr><td><b>Günün sürprizleri</b></td><td colspan='3'>" + " · ".join(f"<b>{r.gunun}.</b> {HIP_AD.get(r.hip, r.hip)} {int(r.kosu)}. koşu <b>{int(r.no)} {e(r.at)}</b> {yuzde(r.qb)} (piyasa {yuzde(r.pm)})" for r in gs[["gunun", "hip", "kosu", "no", "at", "qb", "pm"]].itertuples()) + "</td></tr>")
    gp = [r for r in x.sort_values(["kosu", "no"]).itertuples() if isinstance(getattr(r, "gp", None), dict)]
    if gp:
        s.append("<tr><td><b>GANYAN-PLASE</b> (AGF'ye göre ucuz)</td><td colspan='3'>" + " · ".join(f"<b>{'★ ' if r.gp['sans'] * GP_PAY / r.gp['agf'] >= GP_GUCLU else ''}{int(r.kosu)}. koşu {int(r.no)} {e(r.at)}</b> şans {yuzde(r.gp['sans'])}, AGF {yuzde(r.gp['agf'])}{'' if r.gp['plase'] else ' (yalnız ganyan)'}" for r in gp) + "</td></tr>")
    pi = [(int(k), v) for k, g in x.groupby("kosu") for v in plase_ikilileri(g) if g.dakika.min() > 0]
    if pi:
        s.append("<tr><td><b>PLASE İKİLİ</b> (ikisi de ilk 3)</td><td colspan='3'>" + " · ".join(f"<b>{'★ ' if v['oran'] >= PI_GUCLU else ''}{k}. koşu {v['no'][0]}/{v['no'][1]}</b> şans {yuzde(v['sans'])}" for k, v in pi) + "</td></tr>")
    yr = [r for r in x.sort_values(["kosu", "no"]).itertuples() if isinstance(getattr(r, "yer", None), dict)]
    if yr:
        s.append("<tr><td><b>SAĞLAM FIRSAT</b> (İlk 3 / İlk 4)</td><td colspan='3'>" + " · ".join(f"<b>{int(r.kosu)}. koşu {int(r.no)} {e(r.at)}</b> İlk {r.yer['tur']} {r.yer['oran']:.2f} ({r.yer['saat']}, şans {yuzde(r.yer['sans'])})" for r in yr) + "</td></tr>")
    fr = [r for r in x.sort_values(["kosu", "no"]).itertuples() if isinstance(getattr(r, "firsat", None), dict)]
    if fr:
        s.append("<tr><td><b>FIRSAT</b> (ganyan)</td><td colspan='3'>" + " · ".join(f"<b>{int(r.kosu)}. koşu {int(r.no)} {e(r.at)}</b> {r.firsat['oran']:.2f} ({r.firsat['saat']}, şans {yuzde(r.firsat['sans'])})" for r in fr) + "</td></tr>")
    for kosu, g in x.groupby("kosu"):
        g = g.sort_values("q", ascending=False)
        et = g[g.etiket != ""]
        ka, ks = kac_at(g)
        # Oran gelince özet birleşik sırayla: model ile piyasa 2 kattan çok ayrıştığında modelin 1.'si %23, birleşiğin 1.'si %34 kazandı (120 koşu)
        sk = "qb" if g.qb.notna().all() else "q"
        s.append(f"<tr><td><b>{int(kosu)}. koşu</b></td><td><b>{len(ka)} at yaz: {', '.join(map(str, ka))}</b> ({yuzde(ks)})</td><td>{' · '.join(f'{int(r.no)} {e(r.at)} {yuzde(getattr(r, sk))}' for r in g.sort_values(sk, ascending=False).head(4).itertuples())}</td>"
                 f"<td>{' '.join(f'<span class=\"et {r.etiket}\">{r.etiket} {int(r.no)}</span>' for r in et.itertuples())}</td></tr>")
    dk = deger_kuponlari(x)
    for k in dk:
        if k["tur"] != "ÇİFTE":
            s.append(f"<tr><td><b>Değer altılısı</b> (kanıtlanmadı)</td><td colspan='3'><b>{k['ilk']}-{k['ilk'] + 5}. koşu:</b> {' / '.join(','.join(map(str, a)) for a in k['ayak'])} ({k['n']} kombinasyon, tutma ihtimali {yuzde(k['sans'])})</td></tr>")
    cifte = {k["ilk"]: k for k in dk if k["tur"] == "ÇİFTE"}
    iyi = sorted((k for k in cifte.values() if k["sans"] >= IYI[0] and k["deger"] >= IYI[1]), key=lambda k: -k["deger"])[:3]
    if iyi:
        s.append("<tr><td><b>En iyi çifteler</b></td><td colspan='3'>" + " · ".join(f"<b>{k['ilk']}+{k['ilk'] + 1}. koşu:</b> {' / '.join(','.join(map(str, a)) for a in k['ayak'])} (tutma {yuzde(k['sans'])})" for k in iyi) + "</td></tr>")
    s.append("</table></div></div>")
    for kosu, g in x.groupby("kosu"):
        g = g.sort_values("q", ascending=False)
        r0 = g.iloc[0]
        c = cifte.get(int(kosu))
        ik = f" · Değer çiftesi ({int(kosu)}+{int(kosu) + 1}): {' / '.join(','.join(map(str, a)) for a in c['ayak'])}" if c else ''
        s.append(f"<div class='y'>{int(kosu)}. KOŞU · {r0.saat} · {int(r0.dist)} m {r0.pist} · {e(r0.grp)} · {e(str(r0.tip))} · {len(g)} at{ik}</div><table class='t'><tr>"
                 "<th></th><th>No</th><th>At / orijin</th><th>Model</th><th>Piyasa</th><th>Birleşik</th><th>Kilo</th><th>Kulvar<i>iç/dış galibiyet</i></th><th>HP</th><th>KGS</th><th>Son 6</th>"
                 "<th>Jokey<i>son 30'da galibiyet</i></th><th>Jokey+at<i>galibiyet/koşu</i></th><th>Takı<i>ilk üç / koşu</i></th><th>En iyi derece</th><th>Son 3 galop (400 m)<i>binen, başka şehirdeyse yeri</i></th>")
        for ad, k in KOLON:
            s.append(f"<th>{ad}<i>%{pay.get(k, 0):.0f}</i></th>")
        s.append("<th>Dikkat çeken</th></tr>")
        top = {k: P.loc[g.index, k].max() for _, k in KOLON}
        for i, r in g.iterrows():
            kd = "" if r.kd is None or r.kd != r.kd or abs(r.kd) < .5 else f" <span class='{'dn' if r.kd > 0 else 'up'}'>{r.kd:+g}</span>"
            gal = ""
            if r.gal:
                yeni = [x for x in r.gal if x[1] <= 35]        # yön oku yalnız son 35 günün galoplarından
                ok = "" if len(yeni) < 2 else ("<span class='up'>▲</span>" if yeni[-1][0] < yeni[0][0] - .3 else "<span class='dn'>▼</span>" if yeni[-1][0] > yeni[0][0] + .3 else "＝")
                gal = " ".join(f"{a:.1f}<small>({b})</small>" if b <= 35 else f"<span class='es'>{a:.1f}<small>({b})</small></span>" for a, b in r.gal) + " " + ok
                gal += "<small class='alt2'>" + ", ".join(f"<b class='up'>{e(j)}</b>" if m else e(j) for j, m in r.galj) + (f" · {e(', '.join(r.galy))}" if r.galy else "") + "</small>"
            kul = "".join(f"<small class='alt2'>{ad} {w}/{n}</small>" for ad, (w, u, n) in zip(("iç", "dış"), r.kul) if n)
            tkh = ("<table class='tt'><tr><th></th><th>takılı</th><th>takısız</th><th></th></tr>" + "".join(
                f"<tr class='{'tp' if y > 0 else 'tm' if y < 0 else ''}{' tb' if t == 'Birlikte' else ''}'><td><b>{e(t)}</b>{'<b class=up> yeni</b>' if d_ == '+' else '<b class=dn> çıktı</b>' if d_ == '-' else ''}</td><td>{x}</td><td>{z}</td><td>{e(m)}</td></tr>"
                for t, d_, x, z, y, m in r.tgec) + "</table>") if r.tgec else ""
            j30 = "" if r.j30 is None or r.j30 != r.j30 else f"<small style='display:block;color:#6d7c86'>{int(r.j30)}/{int(r.j30n)}" + (f", {int(r.jac)} biniştir yok" if r.jac and r.jac >= 10 else "") + "</small>"
            jn = f"<span class='jn'>{e(r.jnot.split(':')[0].split(' (')[0])}</span>" if r.jnot else ""
            iv = lambda v: "" if v != v else f"{v:g}"
            s.append(f"<tr><td>{f'<span class=\"et {r.etiket}\">{r.etiket}</span>' if r.etiket else ''}{''.join(f'<small class="es">önce {x}</small>' for x in r.onceki) if 'onceki' in g else ''}</td><td><b>{int(r.no)}</b></td><td class='a'>{e(r['at'])}<small>{e(str(r.baba or ''))}"
                     f"{' / ' + e(str(r.anneba)) if isinstance(r.anneba, str) else ''} · {e(str(r.yas))}</small>{f"<span class='sg'>{e(r.sag)}</span>" if r.sag else ""}</td><td class='mod'>{yuzde(r.q)}</td><td>{yuzde(r.pm)}</td><td><b>{yuzde(r.qb)}</b></td>"
                     f"<td>{iv(r.kilo)}{kd}</td><td><b>{iv(r.start)}</b>{kul}</td><td>{iv(r.hp)}</td><td>{iv(r.kgs)}</td><td>{r.son6_y}</td><td>{e(ad_yaz(r))}{j30}{jn}</td><td>{r.ja}</td><td>{tkh}</td><td>{r.derece_y if 'derece_y' in g else ''}</td><td>{gal}</td>")
            for _, k in KOLON:
                v = P.at[i, k]
                bos = (k == "Galop" and not r.g_n28 == r.g_n28) or (k == "Koşu stili (video)" and r.v_on != r.v_on)
                s.append("<td>–</td>" if bos else f"<td class='{'g1' if v == top[k] and v >= 55 else 'g2' if v >= 80 else 'r1' if v <= 15 else ''}'>{v:.0f}</td>")
            s.append("<td class='n'>" + (f"<b class='jm'>{e(r.jnot)}</b> · " if r.jnot else "") + " · ".join(f"<span class='{'p' if a > 0 else 'm' if a < 0 else 'o'}'>{e(b)}</span>" for a, b in r["not"]) + "".join(f"<div class='kt {'p' if a > 0 else 'm' if a < 0 else 'o'}'>{e(b)}</div>" for a, b in r.ktnot) + "</td></tr>")
        s.append("</table>")
    return "".join(s)


def png_yap(sayfa: str, yol: str):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 2360, "height": 1000}, device_scale_factor=1.5)
        pg.set_content(sayfa)
        w = pg.evaluate("Math.max(...[...document.querySelectorAll('table.t')].map(t=>t.offsetWidth))+52")
        pg.evaluate(f"document.body.style.width='{w}px'")
        pg.set_viewport_size({"width": int(w), "height": 1000})
        pg.screenshot(path=yol, full_page=True)
        b.close()
    from PIL import Image
    Image.open(yol).convert("RGB").quantize(128, dither=Image.Dither.NONE).save(yol, optimize=True)     # 5 MB -> ~1 MB
