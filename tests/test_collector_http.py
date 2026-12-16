import unittest
from unittest.mock import Mock

import requests

from tjk.collector import TJKCollector


class CollectorHttpTests(unittest.TestCase):
    def test_rate_limit_response_is_not_retried(self):
        collector = TJKCollector("https://www.tjk.org", delay_seconds=1.5)
        response = Mock(status_code=429, headers={"Retry-After": "120"})
        response.raise_for_status.side_effect = requests.HTTPError("429 Too Many Requests")
        collector.session.request = Mock(return_value=response)

        with self.assertRaises(requests.HTTPError):
            collector._request("GET", "https://www.tjk.org/TR/YarisSever/Query/Page/KosuSorgulama")

        self.assertEqual(collector.session.request.call_count, 1)


if __name__ == "__main__":
    unittest.main()
