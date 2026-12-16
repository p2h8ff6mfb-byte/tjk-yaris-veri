import unittest
from datetime import date
from tjk.collector import normalize_race_winner


class RaceNormalizationTests(unittest.TestCase):
    def test_tjk_winner_row(self):
        row = {
            "Tarih": "03.09.2026", "Şehir": "Ankara", "Koşu": "1",
            "Grup": "3 Yaşlı İngilizler", "Koşu Cinsi": "SATIŞ 4",
            "Mesafe": "1900", "Pist": "Çim", "Sıklet": "56",
            "Orijin (Baba-Anne)": "BATTLEGROUND - BLACK PUNCH",
            "İkramiye": "730.000", "Birinci": "LADY GROUND",
            "Yaş": "3y d d", "Derece": "1.56.09", "H. Puanı": "49",
        }
        result = normalize_race_winner(row)
        self.assertEqual(result["race_date"], date(2026, 9, 3))
        self.assertEqual(result["prize_money"], 730000)
        self.assertEqual(result["winner_name"], "LADY GROUND")
        self.assertEqual(result["distance_m"], 1900)

    def test_rejects_incomplete_rows(self):
        self.assertIsNone(normalize_race_winner({"Tarih": "03.09.2026"}))


if __name__ == "__main__":
    unittest.main()
