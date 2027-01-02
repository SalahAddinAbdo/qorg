"""Source contracts for managed memo upgrades and compact configured My Work KPIs."""
from pathlib import Path
import json
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CompactMemorandumPresentationTests(unittest.TestCase):
    def test_both_managed_formats_force_black_content_and_keep_previous_hash(self):
        base = ROOT / "qorg" / "organizational_correspondence"
        registry = json.loads((base / "managed_template_hashes.json").read_text())
        editions = (
            ("Official Memorandum", "official_memorandum.html",
             "fa25c5239b5bc3bf5f742641017ff41156c865e467184d7997a473f81c831b48"),
            ("Official Memorandum - Without Signatures", "official_memorandum_without_signatures.html",
             "120feae34a3c3a42a701e0ef4e284688feba3c9c57004ad4279577a988980537"),
        )
        bodies = []
        for name, filename, previous_hash in editions:
            html = (base / "templates" / filename).read_text()
            self.assertIn(previous_hash, registry[name])
            self.assertIn("{{ doc.body|safe }}", html)
            self.assertRegex(html, r"\.official-memo, \.official-memo \* \{color:#000 !important;-webkit-text-fill-color:#000 !important;\}")
            self.assertIn('class="letter-head"', html)
            self.assertIn('id="footer-html"', html)
            bodies.append(html.splitlines()[2:])
        self.assertEqual(*bodies)

    def test_only_direct_my_work_cards_have_width_independent_height(self):
        css = (ROOT / "public" / "css" / "experience_shared_pages.css").read_text()
        selector = ".experience-my-work > .experience-configured-metrics > .experience-configured-metric.qorg-wp-metric"
        rules = css.split("/* My Work direct KPI cards:", 1)[1]
        self.assertIn(selector + "{", rules)
        self.assertIn("block-size:max(calc(", rules)
        self.assertIn("-webkit-line-clamp:2", rules)
        self.assertNotIn(".experience-executive-brief", rules)
        js = (ROOT / "public" / "js" / "experience_page_components.js").read_text()
        self.assertIn(".text(__(item.label)).attr('title', __(item.label)).appendTo(button)", js)
