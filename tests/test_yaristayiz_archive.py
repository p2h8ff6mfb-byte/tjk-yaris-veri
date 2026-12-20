import json
import tempfile
import unittest
from pathlib import Path

from tjk.yaristayiz_archive import (content_hash, extract_page, is_candidate_url, load_archive_state,
                                    should_fetch, url_date)

HTML = """<html><head><title>İzmir 20 Aralık 2026 Programı</title></head><body>
<a href="/at-yarisi-sonuclari/2026-12-19">dün</a><a href="/hakkimizda">h</a><a href="https://example.com/x">x</a>
<a href="/izmir/20-12-2026">bugün</a><a href="/at-yarisi-sonuclari?page=2">sonraki</a>
<table><tr><th>No</th><th>At</th><th>Jokey</th><th>Kg</th></tr>
<tr><td>1 (5)</td><td>BRAVE ARES</td><td>N.AVCİ</td><td>57</td></tr></table></body></html>"""


class YaristayizTests(unittest.TestCase):
    def test_url_helpers(self):
        self.assertEqual(url_date("https://yaristayiz.com/izmir/20-12-2026"), "2026-12-20")
        self.assertEqual(url_date("https://yaristayiz.com/at-yarisi-sonuclari/2026-12-19"), "2026-12-19")
        self.assertTrue(is_candidate_url("https://yaristayiz.com/at-yarisi-sonuclari?page=2"))
        self.assertFalse(is_candidate_url("https://yaristayiz.com/hakkimizda"))
        self.assertFalse(is_candidate_url("https://example.com/izmir/20-12-2026"))

    def test_extract_page_keeps_tables_links_and_text(self):
        rec = extract_page(HTML, "https://yaristayiz.com/izmir/20-12-2026")
        self.assertEqual(rec["page_date"], "2026-12-20")
        self.assertEqual(rec["tables"][0]["rows"][0], {"No": "1 (5)", "At": "BRAVE ARES", "Jokey": "N.AVCİ", "Kg": "57"})
        self.assertEqual(len(rec["links"]), 3)
        self.assertIn("BRAVE ARES", rec["visible_text"])

    def test_past_pages_archived_once_future_pages_refreshed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "y.jsonl"
            rec = extract_page(HTML, "https://yaristayiz.com/izmir/18-12-2026")
            rec.update(captured_at="2026-12-19T10:00:00+03:00", content_hash=content_hash(rec))
            path.write_text(json.dumps(rec, ensure_ascii=False) + "\n", encoding="utf-8")
            state = load_archive_state(str(path))
            self.assertFalse(should_fetch("https://yaristayiz.com/izmir/18-12-2026", state, "2026-12-20"))
            self.assertTrue(should_fetch("https://yaristayiz.com/izmir/20-12-2026", state, "2026-12-20"))
            self.assertTrue(should_fetch("https://yaristayiz.com/", state, "2026-12-20"))


if __name__ == "__main__":
    unittest.main()
