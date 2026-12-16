import unittest
from tjk.sources import SOURCES, source_url

class SourceInventoryTests(unittest.TestCase):
    def test_all_sources_use_tjk_https(self):
        urls = [source_url("https://www.tjk.org/", source) for source in SOURCES]
        self.assertTrue(urls)
        self.assertTrue(all(url.startswith("https://www.tjk.org/TR/") for url in urls))
        self.assertEqual(len(urls), len(set(urls)))

    def test_core_sources_are_present(self):
        keys = {source.key for source in SOURCES}
        self.assertTrue({"daily_program", "race_query", "workout_stats", "yearly_program"} <= keys)

if __name__ == "__main__":
    unittest.main()
