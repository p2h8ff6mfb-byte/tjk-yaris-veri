import unittest
from unittest.mock import Mock

from tjk.collector import TJKCollector
from tjk.sources import SOURCES


class CollectorPaginationTests(unittest.TestCase):
    def test_crawl_source_uses_filtered_start_url_and_follows_observed_form(self):
        collector = TJKCollector("https://www.tjk.org", delay_seconds=1.5)
        first_html = """<form action="/TR/YarisSever/Query/DataRows/IdmanIstatistikleri" method="post">
          <input type="hidden" name="PageNumber" value="1">
          <input type="hidden" name="Sort" value="Tarih desc">
          <button>Daha Fazla Sonuç Göster</button>
        </form><table><tr><th>At Adı</th></tr><tr><td>TEST ATI</td></tr></table>"""
        second_html = """<table><tr><th>At Adı</th></tr><tr><td>İKİNCİ AT</td></tr></table>"""
        collector.fetch = Mock(return_value={
            "url": "https://www.tjk.org/TR/YarisSever/Query/Page/IdmanIstatistikleri?QueryParameter_ATADI=TEST",
            "status": 200, "content_type": "text/html", "sha256": "page-1",
            "tables": [[["At Adı"], ["TEST ATI"]]], "html": first_html,
        })
        collector.fetch_action = Mock(return_value={
            "url": "https://www.tjk.org/TR/YarisSever/Query/DataRows/IdmanIstatistikleri",
            "status": 200, "content_type": "text/html", "sha256": "page-2",
            "tables": [[["At Adı"], ["İKİNCİ AT"]]], "html": second_html,
        })

        source = next(s for s in SOURCES if s.key == "workout_stats")
        start_url = "https://www.tjk.org/TR/YarisSever/Query/Page/IdmanIstatistikleri?QueryParameter_ATADI=TEST"
        pages = collector.crawl_source(source.key, max_pages=5, start_url=start_url)

        collector.fetch.assert_called_once_with(start_url)
        collector.fetch_action.assert_called_once()
        self.assertEqual(len(pages), 2)
        self.assertEqual(pages[0]["records"][0]["At Adı"], "TEST ATI")
        self.assertEqual(pages[1]["records"][0]["At Adı"], "İKİNCİ AT")

    def test_429_fail_fast_mode_does_not_retry(self):
        import requests
        collector = TJKCollector("https://www.tjk.org", delay_seconds=1.5, retry_rate_limits=False)
        response = Mock(status_code=429, headers={"Retry-After": "120"})
        response.raise_for_status.side_effect = requests.HTTPError("429")
        collector.session.request = Mock(return_value=response)
        with self.assertRaises(requests.HTTPError):
            collector._request("GET", "https://www.tjk.org/TR/YarisSever/Query/Page/Atlar")
        collector.session.request.assert_called_once()

    def test_rejects_non_tjk_start_url(self):
        collector = TJKCollector("https://www.tjk.org")
        with self.assertRaises(ValueError):
            collector.crawl_source("workout_stats", start_url="https://example.com")

    def test_fetch_action_increments_observed_page_number(self):
        from tjk.pagination import PageAction
        collector = TJKCollector("https://www.tjk.org", delay_seconds=1.5)
        response = Mock(status_code=200, text="<table></table>", url="https://www.tjk.org/TR/YarisSever/Query/DataRows/Atlar", headers={"content-type":"text/html"})
        collector._request = Mock(return_value=response)
        action = PageAction("POST", "https://www.tjk.org/TR/YarisSever/Query/DataRows/Atlar", {"PageNumber":"1","Sort":"AtIsmi"}, "Daha Fazla Sonuç Göster")
        collector.fetch_action(action)
        kwargs = collector._request.call_args.kwargs
        self.assertEqual(kwargs["data"]["PageNumber"], "2")
        self.assertEqual(kwargs["data"]["Sort"], "AtIsmi")

    def test_crawl_source_can_resume_at_later_page(self):
        from tjk.pagination import PageAction
        collector = TJKCollector("https://www.tjk.org", delay_seconds=1.5)
        first_html = """<form action="/TR/YarisSever/Query/DataRows/Atlar" method="post">
          <input type="hidden" name="PageNumber" value="1">
          <input type="hidden" name="Sort" value="AtIsmi">
          <button>Daha Fazla Sonuç Göster</button>
        </form>"""
        collector.fetch = Mock(return_value={"url":"https://www.tjk.org/TR/YarisSever/Query/Page/Atlar","status":200,"content_type":"text/html","sha256":"seed","tables":[],"html":first_html})
        captured = {}
        def next_page(action):
            captured.update(action.data)
            return {"url":action.url,"status":200,"content_type":"text/html","sha256":"page-8","tables":[[["At"],["HORSE 8"]]],"html":"<table><tr><th>At</th></tr><tr><td>HORSE 8</td></tr></table>"}
        collector.fetch_action = Mock(side_effect=next_page)
        pages = collector.crawl_source("horse_query", max_pages=1, start_page=8)
        self.assertEqual(captured["PageNumber"], "8")
        self.assertEqual(captured["Sort"], "AtIsmi")
        self.assertEqual(pages[0]["page_number"], 8)


if __name__ == "__main__":
    unittest.main()
