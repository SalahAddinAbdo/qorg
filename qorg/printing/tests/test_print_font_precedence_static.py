"""Isolated source-level tests for Q Universal print font precedence.
Run with python -m unittest qorg.printing.tests.test_print_font_precedence_static
This is NOT a Frappe runtime or PDF engine integration test.
"""
import unittest
from pathlib import Path
from jinja2 import Environment, StrictUndefined

class TestPrintFontPrecedence(unittest.TestCase):
    def test_rule_precedence(self):
        path = Path(__file__).resolve().parents[1] / "templates" / "universal_dynamic_print_format.html"
        template = path.read_text(encoding="utf-8").split("{# Q ORG PRINT PROFILE", 1)[0]
        cases = [
            ([], "Almarai|Inter"),
            ([{"enabled": 1, "document_type": "Sales Invoice", "target_print_format": "", "qorg_print_font_ar": "Cairo", "qorg_print_font_en": ""}], "Cairo|Inter"),
            ([{"enabled": 0, "document_type": "Sales Invoice", "target_print_format": "", "qorg_print_font_ar": "Cairo", "qorg_print_font_en": "Roboto"}], "Almarai|Inter"),
        ]
        for rules, expected in cases:
            with self.subTest(expected=expected):
                rendered = Environment(undefined=StrictUndefined).from_string(template + "{{ qorg_fonts.ar }}|{{ qorg_fonts.en }}").render(
                    print_settings={"qorg_print_font_ar": "Almarai", "qorg_print_font_en": "Inter", "qorg_rules": rules},
                    doc={"doctype": "Sales Invoice"}, print_format="Q Universal - Sales Invoice")
                self.assertTrue(rendered.strip().endswith(expected))
