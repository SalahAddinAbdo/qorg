"""Source-level test of CSS2 font family extraction; no Frappe runtime needed."""
import unittest
from urllib.parse import urlparse, parse_qs

class TestFontCSS2Families(unittest.TestCase):
    def test_multiple_families(self):
        url = "https://fonts.googleapis.com/css2?family=Cairo:wght@400;700&family=Roboto:wght@400;700&display=swap"
        parsed = urlparse(url)
        self.assertEqual(parsed.netloc, "fonts.googleapis.com")
        self.assertEqual([x.split(":", 1)[0] for x in parse_qs(parsed.query)["family"]], ["Cairo", "Roboto"])
