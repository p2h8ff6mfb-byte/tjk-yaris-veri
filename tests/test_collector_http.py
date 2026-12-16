import unittest
from unittest.mock import Mock, patch

import requests

from tjk.collector import TJKCollector


class CollectorHttpTests(unittest.TestCase):
    def test_rate_limit_retries_after_cooldown_and_succeeds(self):
        collector = TJKCollector("https://www.tjk.org", delay_seconds=1.5)
        limited = Mock(status_code=429, headers={"Retry-After": "0"})
        success = Mock(status_code=200, headers={})
        success.raise_for_status.return_value = None
        collector.session.request = Mock(side_effect=[limited, success])

        with patch("tjk.collector.time.sleep"):
            response = collector._request("GET", "https://www.tjk.org/TR/YarisSever/Query/Page/KosuSorgulama")

        self.assertIs(response, success)
        self.assertEqual(collector.session.request.call_count, 2)

    def test_rate_limit_stops_after_bounded_retries(self):
        collector = TJKCollector("https://www.tjk.org", delay_seconds=1.5)
        limited = Mock(status_code=429, headers={"Retry-After": "0"})
        limited.raise_for_status.side_effect = requests.HTTPError("429 Too Many Requests")
        collector.session.request = Mock(return_value=limited)

        with patch("tjk.collector.time.sleep"):
            with self.assertRaises(requests.HTTPError):
                collector._request("GET", "https://www.tjk.org/TR/YarisSever/Query/Page/KosuSorgulama")

        self.assertEqual(collector.session.request.call_count, 4)


if __name__ == "__main__":
    unittest.main()
