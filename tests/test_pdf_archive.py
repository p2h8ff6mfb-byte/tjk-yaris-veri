import unittest\nimport tempfile\nfrom pathlib import Path\nfrom tjk.pdf_archive import append_pdf_archive
from tjk.pdf_archive import validate_pdf_url, extract_result_pdf


class ResultPdfTests(unittest.TestCase):
    def test_only_official_https_host_is_allowed(self):
        validate_pdf_url("https://medya-cdn.tjk.org/raporftp/sample.pdf")
        with self.assertRaises(ValueError):
            validate_pdf_url("http://medya-cdn.tjk.org/sample.pdf")
        with self.assertRaises(ValueError):
            validate_pdf_url("https://example.com/sample.pdf")

    def test_append_archive_deduplicates_by_checksum(self):\n        record = {"sha256": "abc123", "text": "race results"}\n        with tempfile.TemporaryDirectory() as directory:\n            target = str(Path(directory) / "results.jsonl")\n            self.assertTrue(append_pdf_archive(record, target))\n            self.assertFalse(append_pdf_archive(record, target))\n            self.assertEqual(len(Path(target).read_text(encoding="utf-8").splitlines()), 1)\n\n    def test_rejects_non_pdf_bytes(self):
        with self.assertRaises(ValueError):
            extract_result_pdf(b"not a pdf", "https://medya-cdn.tjk.org/sample.pdf")


if __name__ == "__main__":
    unittest.main()
