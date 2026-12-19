import json
import tempfile
import unittest
from pathlib import Path

from tjk.ganyanmetrik_bulletin import append_snapshots, parse_bulletin_day

URL = "https://www.ganyanmetrik.com/y/adana/2026-12-19"
HTML = """<html><body><h1>Adana 19 Aralık 2026</h1>
<h3>1. Koşu</h3><p>14:30 · 1300 m · Kum</p>
<p>GanyanMetrik favorileri</p><p>1) 1 KARASERHAN · 2) 6 MADAM DAISY · 3) 5 SAVAŞÇI</p>
<h3>2. Koşu</h3><p>15:00 · 1400 m · Kum</p>
<p>GanyanMetrik favorileri</p><p>1) 4 SUPER BLOOM · 2) 3 DOĞAN ASLANIM · 3) 2 NOBLE CREST</p>
<h3>3. Koşu</h3><p>15:30 · 2200 m · Kum</p><p>Model sıralaması ve puanlar ücretsiz üyelikle bültende</p>
</body></html>"""


class BulletinTests(unittest.TestCase):
    def test_parses_public_rankings_and_gated_race(self):
        snap = parse_bulletin_day(HTML, URL, captured_at="2026-12-19T08:20:00+03:00")
        self.assertEqual(snap["venue_slug"], "adana")
        self.assertEqual(snap["race_date"], "2026-12-19")
        self.assertEqual(len(snap["races"]), 3)
        first = snap["races"][0]
        self.assertEqual(first["distance_m"], 1300)
        self.assertEqual([r["no"] for r in first["ranking_top3"]], [1, 6, 5])
        self.assertEqual(first["ranking_top3"][1]["name"], "MADAM DAISY")
        self.assertTrue(snap["races"][2]["gated"])
        self.assertEqual(snap["races"][2]["ranking_top3"], [])

    def test_rejects_foreign_url(self):
        with self.assertRaises(ValueError):
            parse_bulletin_day(HTML, "https://example.com/y/adana/2026-12-19")

    def test_unchanged_page_is_not_stored_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "b.jsonl")
            a = parse_bulletin_day(HTML, URL, captured_at="2026-12-19T08:20:00+03:00")
            b = parse_bulletin_day(HTML, URL, captured_at="2026-12-19T11:20:00+03:00")
            self.assertEqual(append_snapshots([a], path), 1)
            self.assertEqual(append_snapshots([b], path), 0)
            changed = HTML.replace("3) 5 SAVAŞÇI", "3) 2 DENEME")
            c = parse_bulletin_day(changed, URL, captured_at="2026-12-19T13:20:00+03:00")
            self.assertEqual(append_snapshots([c], path), 1)
            self.assertEqual(len(Path(path).read_text(encoding="utf-8").strip().splitlines()), 2)
            self.assertIn("visible_text", json.loads(Path(path).read_text(encoding="utf-8").splitlines()[0]))


if __name__ == "__main__":
    unittest.main()
