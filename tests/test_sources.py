import unittest
from tjk.sources import SOURCES, source_url
from tjk.collector import TJKCollector

class SourceInventoryTests(unittest.TestCase):
    def test_confirmed_sources_are_present(self):
        keys = {source.key for source in SOURCES}
        self.assertTrue({"race_query", "horse_query", "workout_stats", "sitemap"} <= keys)

    def test_urls_use_tjk_https(self):
        urls = [source_url("https://www.tjk.org/", source) for source in SOURCES]
        self.assertTrue(all(url.startswith("https://www.tjk.org/TR/") for url in urls))
        self.assertEqual(len(urls), len(set(urls)))

    def test_workout_search_parameter_is_encoded(self):
        source = next(x for x in SOURCES if x.key == "workout_stats")
        url = source_url("https://www.tjk.org", source, {"1": "1", "QueryParameter_ATADI": "AŞK"})
        self.assertIn("QueryParameter_ATADI=A%C5%9EK", url)

    def test_table_rows_are_mapped_to_headers(self):
        page = {"tables": [[["At Adı", "800m"], ["ÖRNEK", "0.52.30"]]]}
        rows = TJKCollector.table_records(page)
        self.assertEqual(rows[0]["At Adı"], "ÖRNEK")
        self.assertEqual(rows[0]["800m"], "0.52.30")

if __name__ == "__main__":
    unittest.main()
