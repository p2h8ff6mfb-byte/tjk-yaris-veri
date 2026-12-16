import unittest
from tjk.pagination import discover_page_action, describe_controls


class PaginationTests(unittest.TestCase):
    def test_discovers_next_link(self):
        html = '<a href="/TR/Page/2">Sonraki</a>'
        action = discover_page_action(html, "https://www.tjk.org/TR/Page/1")
        self.assertEqual(action.method, "GET")
        self.assertEqual(action.url, "https://www.tjk.org/TR/Page/2")

    def test_discovers_form_submit(self):
        html = """<form action="/search" method="post">
        <input name="page" value="1"><button name="next" value="1">Daha Fazla Sonuç Göster</button>
        </form>"""
        action = discover_page_action(html, "https://www.tjk.org/TR/Page")
        self.assertEqual(action.method, "POST")
        self.assertEqual(action.data["page"], "1")
        self.assertEqual(action.data["next"], "1")

    def test_reports_js_controls_without_guessing(self):
        html = '<button onclick="loadMore()">Daha Fazla Sonuç Göster</button><script>function loadMore(){ ajax(); }</script>'
        self.assertIsNone(discover_page_action(html, "https://www.tjk.org/"))
        self.assertTrue(describe_controls(html)["scripts"])


if __name__ == "__main__":
    unittest.main()
