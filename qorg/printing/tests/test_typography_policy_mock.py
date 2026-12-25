"""Pure mock tests for QOrg print font precedence and HTML injection."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path

class Row(dict):
    def __getattr__(self, key): return self.get(key)

class FontTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fake = types.ModuleType("frappe")
        fake.db = types.SimpleNamespace(exists=lambda *args: True)
        fake.whitelist = lambda *args, **kwargs: (lambda fn: fn)
        cls.settings = Row(qorg_print_font_ar="Almarai", qorg_print_font_en="Inter", qorg_rules=[])
        fake.get_single = lambda name: cls.settings
        cls.previous = sys.modules.get("frappe")
        sys.modules["frappe"] = fake
        path = Path(__file__).resolve().parents[1] / "typography.py"
        spec = importlib.util.spec_from_file_location("qorg_typography_under_test", path)
        cls.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.module)

    @classmethod
    def tearDownClass(cls):
        if cls.previous is None: sys.modules.pop("frappe", None)
        else: sys.modules["frappe"] = cls.previous

    def setUp(self): self.settings["qorg_rules"] = []

    def test_global_defaults(self):
        self.assertEqual(self.module.resolve_fonts("Material Request", "Standard"), {"ar":"Almarai","en":"Inter"})

    def test_exact_over_generic(self):
        self.settings["qorg_rules"] = [
            Row(enabled=1, document_type="Official Memorandum", target_print_format="", idx=1, qorg_print_font_ar="Cairo"),
            Row(enabled=1, document_type="Official Memorandum", target_print_format="Official Memorandum", idx=2, qorg_print_font_ar="Noto Sans Arabic")]
        self.assertEqual(self.module.resolve_fonts("Official Memorandum", "Official Memorandum")["ar"], "Noto Sans Arabic")
        self.assertEqual(self.module.resolve_fonts("Official Memorandum", "Other")["ar"], "Cairo")

    def test_disabled_rule_and_blank_inheritance(self):
        self.settings["qorg_rules"] = [Row(enabled=0,document_type="Material Request",target_print_format="",idx=1,qorg_print_font_ar="Cairo"), Row(enabled=1,document_type="Material Request",target_print_format="",idx=2,qorg_print_font_ar="",qorg_print_font_en="Almarai")]
        self.assertEqual(self.module.resolve_fonts("Material Request", "Standard"), {"ar":"Almarai","en":"Almarai"})

    def test_idempotence(self):
        html="<div class='print-format'>Hello</div>"
        first=self.module.inject_typography(html,"Material Request","Standard")
        self.assertEqual(first,self.module.inject_typography(first,"Material Request","Standard"))

if __name__ == "__main__": unittest.main()
