import tempfile
import unittest
from pathlib import Path

from tjk.habergazetesi_program import append_programs, parse_program_article

URL = "https://www.habergazetesi.com.tr/antalya-at-yarisi-programi-18-aralik-cuma-tjk-kosu-saatleri-atlar-ve-jokeyler"
HTML = """<html><head><meta property="article:published_time" content="2026-12-17T10:40:00+03:00"></head><body>
<article><h1>Antalya At Yarışı Programı 18 Aralık Cuma: TJK Koşu Saatleri, Atlar ve Jokeyler</h1>
<h2>1. Koşu – 14.30 | 1300 m | Kum | Maiden</h2>
<table><tr><th>No</th><th>At</th><th>Jokey</th><th>Kilo</th><th>Kulvar</th></tr>
<tr><td>1</td><td>Petit Prince</td><td>A. Aslan</td><td>59</td><td>5</td></tr>
<tr><td>2</td><td>Azizoğlum</td><td>S. Yazıcıoğlu</td><td>54</td><td>8</td></tr></table>
<h2>2. Koşu – 15.00 | 1400 m | Kum | Şartlı 5</h2>
<table><tr><th>No</th><th>At</th><th>Jokey</th><th>Kilo</th><th>Kulvar</th></tr>
<tr><td>1</td><td>Çağanım</td><td>Ser. Yıldız</td><td>59</td><td>3</td></tr></table>
</article></body></html>"""


class ProgramTests(unittest.TestCase):
    def test_parses_races_and_kulvar(self):
        rec = parse_program_article(HTML, URL)
        self.assertEqual(rec["venue_slug"], "antalya")
        self.assertEqual(rec["race_date"], "2026-12-18")
        self.assertEqual(rec["parse_status"], "tables_parsed")
        self.assertEqual(len(rec["races"]), 2)
        r1 = rec["races"][0]
        self.assertEqual((r1["time"], r1["distance_m"]), ("14:30", 1300))
        self.assertEqual(r1["entries"][0], {"No": "1", "At": "Petit Prince", "Jokey": "A. Aslan", "Kilo": "59", "Kulvar": "5"})

    def test_rejects_foreign_url(self):
        with self.assertRaises(ValueError):
            parse_program_article(HTML, "https://example.com/x")

    def test_same_content_not_stored_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "p.jsonl")
            self.assertEqual(append_programs([parse_program_article(HTML, URL)], path), 1)
            self.assertEqual(append_programs([parse_program_article(HTML, URL)], path), 0)


HTML2 = """<html><body><article><h1>19 Aralık Cumartesi Adana At Yarışı Programı: TJK Yarış Bülteni</h1>
<table><tr><th>Koşu</th><th>Saat</th></tr><tr><td>1</td><td>14.30</td></tr></table>
<h2>1. Koşu – Saat 14.30</h2><p>1300 metre kum pistte Maiden koşusu. 3 numaralı Kralın Oğlu ile 8 numaralı Akgül Hanım eküri olarak yer alıyor.</p>
<table><tr><th>No</th><th>Atın Adı</th><th>Jokey</th><th>Kilo</th><th>Handikap Puanı</th></tr>
<tr><td>1</td><td>KARASERHAN</td><td>Mert Uyar</td><td>57</td><td>32</td></tr>
<tr><td>2</td><td>AS TEKKAN</td><td>Enes Atlamaz</td><td>53</td><td>—</td></tr></table>
<h2>1. Koşu – Saat 14.30</h2></article></body></html>"""
URL2 = "https://www.habergazetesi.com.tr/19-aralik-cumartesi-adana-at-yarisi-programi-tjk-yaris-bulteni"


class ProgramLayout2Tests(unittest.TestCase):
    def test_atin_adi_header_duplicate_heading_and_ekuri(self):
        rec = parse_program_article(HTML2, URL2)
        self.assertEqual(rec["parse_status"], "tables_parsed")
        self.assertEqual(len(rec["races"]), 1)
        race = rec["races"][0]
        self.assertEqual(len(race["entries"]), 2)
        self.assertEqual(race["entries"][1]["Handikap Puanı"], "—")
        self.assertEqual([[e["no"] for e in p] for p in race["ekuri"]], [[3, 8]])


if __name__ == "__main__":
    unittest.main()
