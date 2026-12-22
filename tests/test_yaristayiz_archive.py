import json
import tempfile
import unittest
from pathlib import Path

from tjk.yaristayiz_archive import (backfill_urls, parse_runner_row, content_hash, extract_page, is_candidate_url, load_archive_state,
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


PROGRAM_ROW = {'No ST': '1 ( 2 )', 'At İsmi': 'AEGEAN POWER 2y d e KG K DB SK KINOWA / BLACK OR WHITE A.SÖZEN',
               'Jokey': '2y d e KG K DB SK A.SÖZEN 59 Kg 59 Kg', 'Sahip / Antrenör': 'H.BEKTAŞ / AL.BEKTAŞ',
               'Son 6': 'Son 6 0 0 0 0 0 0 Veri yok', 'Hnd': 'Handikap 32', 'KGS': 'KGS 50',
               'AGF': 'AGF % 15.02 ( 3 )', 'Ganyan': 'Ganyan 5.50'}
RESULT_ROW = {'Sıra': '1', 'No & At İsmi': '( 2 ) AS TEKKAN 3y a e KG K TAYKUT / ATLIGÜL E.ATLAMAZ', 'ST': 'ST 5',
              'Jokey': '3y a e KG K E.ATLAMAZ 53 Kg +2 (AP) (AP) 53 Kg +2', 'Sahip / Antrenör': 'Ş.ATLI / M.ARSLAN',
              'Hnd.': 'Hnd. -', 'Ganyan': 'Ganyan 4.75', 'AGF': 'AGF % 11.77 ( 4 )', 'Derece': 'Derece 1.36.27', 'Fark': 'Fark 3B'}


class RowParsingTests(unittest.TestCase):
    def test_program_row(self):
        r = parse_runner_row(PROGRAM_ROW)
        self.assertEqual((r["no"], r["kulvar"], r["name"]), (1, 2, "AEGEAN POWER"))
        self.assertEqual((r["age_sex_color"], r["jockey"], r["weight_kg"]), ("2y d e", "A.SÖZEN", 59.0))
        self.assertEqual((r["owner"], r["trainer"], r["handicap"], r["kgs"]), ("H.BEKTAŞ", "AL.BEKTAŞ", 32.0, 50.0))
        self.assertEqual((r["agf_pct"], r["agf_rank"], r["ganyan"]), (15.02, 3, 5.5))

    def test_result_row(self):
        r = parse_runner_row(RESULT_ROW)
        self.assertEqual((r["no"], r["kulvar"], r["name"], r["finish"]), (2, 5, "AS TEKKAN", 1))
        self.assertEqual((r["finish_time"], r["margin"], r["ganyan"], r["apprentice"]), ("1.36.27", "3B", 4.75, True))
        self.assertIsNone(r.get("handicap"))

    def test_backfill_urls(self):
        urls = backfill_urls("2026-12-20", 2)
        self.assertEqual(len(urls), 20)
        self.assertIn("https://yaristayiz.com/at-yarisi-sonuclari?tarih=2026-12-19&yer=izmir", urls)
        self.assertEqual(url_date(urls[0]), "2026-12-19")


class EmptyDayTests(unittest.TestCase):
    def test_empty_past_days_are_not_fetched_again(self):
        import tempfile
        from unittest import mock
        import tjk.yaristayiz_archive as ya

        calls = []

        class Session:
            def get(self, url, **kwargs):
                calls.append(url)
                return mock.Mock(text="<html><body>yok</body></html>", raise_for_status=lambda: None)

        with tempfile.TemporaryDirectory() as folder, mock.patch.object(ya.requests, "Session", Session):
            for _ in range(2):
                ya.crawl(folder + "/yaristayiz-pages.jsonl", max_pages=500, delay=0, backfill_days=2)
        dated = [u for u in calls if "tarih=" in u and ya.istanbul_today() not in u]
        self.assertTrue(any(ya.istanbul_today() in u for u in calls))
        self.assertEqual(len(dated), len(set(dated)))
        self.assertEqual(len(dated), 20)


if __name__ == "__main__":
    unittest.main()
