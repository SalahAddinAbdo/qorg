"""Print configuration regression tests with isolated Frappe imports."""
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class Row(dict):
    def __getattr__(self, name):
        return self.get(name)


class PrintPolicyTest(unittest.TestCase):
    def setUp(self):
        fake = types.ModuleType("frappe")
        fake.whitelist = lambda *a, **kw: lambda fn: fn
        self.settings = Row(qorg_print_font_ar="Almarai", qorg_print_font_en="Inter", qorg_rules=[])
        fake.db = types.SimpleNamespace(exists=lambda *a: True, get_value=lambda *a: "Custom")
        fake.has_permission = lambda *a: True
        self.requested = []
        def get_single(name):
            self.requested.append(name)
            return self.settings
        fake.get_single = get_single
        service = types.ModuleType("qorg.qorg.design_system.service")
        service.SETTINGS = "Design System Settings"
        service.get_local_font_faces = lambda: [
            {"family":"ExampleFont","weight":400,"subset":"latin","url":"/assets/qorg/fonts/ExampleFont-400-latin.woff2"},
            {"family":"BadFont","weight":400,"subset":"latin","url":"/assets/qorg/fonts/../../bad.woff2"},
        ]
        fake._ = lambda s: s
        utils = types.ModuleType("frappe.utils")
        utils.cint = lambda v: int(v or 0)
        utils.flt = lambda v: float(v or 0)
        self.modules = patch.dict(sys.modules, {"frappe":fake, "frappe.utils":utils, service.__name__:service})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.typography = self.load("typography")
        self.options = self.load("font_options")

    def load(self, name):
        spec = importlib.util.spec_from_file_location("print_policy_"+name, ROOT/"printing"/(name+".py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_standalone_website_context_is_scoped_and_idempotent(self):
        provision = types.ModuleType("qorg.printing.provisioning")
        provision.upgrade_numbering_asset_urls = lambda html: html
        provision._with_browser_numbering = lambda html, *args: html
        provision._browser_numbering_bootstrap = lambda dt, fmt: (
            f'<div id="qorg-browser-print-context" data-doctype="{dt}" data-print-format="{fmt}" hidden></div>\n'
            '<script src="browser_print_page_numbering_v3.js"></script>')
        fake = sys.modules["frappe"]
        fake.db.get_single_value = lambda *args: 1
        with patch.dict(sys.modules, {provision.__name__: provision,
                                     "qorg.printing.typography": self.typography}):
            integration = self.load("browser_integration")
            original = '<!DOCTYPE html><html><head></head><body class="print-format-doc">Record</body></html>'
            ctx = dict(path="printview", standalone=True, doctype="Task", print_format="Visual",
                       body=original, no_letterhead=0)
            integration.update_printview_context(ctx)
            rendered = ctx["body"]
            self.assertTrue(rendered.startswith("<!DOCTYPE html>"))
            self.assertIn('data-print-format="Visual"', rendered)
            self.assertIn('data-repeat="1"', rendered)
            self.assertIn('data-no-letterhead="0"', rendered)
            integration.update_printview_context(ctx)
            self.assertEqual(rendered, ctx["body"])
            for unrelated in (dict(ctx, path="other", body=original),
                              dict(ctx, standalone=False, body=original)):
                integration.update_printview_context(unrelated)
                self.assertEqual(original, unrelated["body"])

    def test_font_options_use_current_settings_and_packaged_families(self):
        options = self.options.get_print_font_options()
        self.assertEqual(self.requested, ["Print Settings", "Design System Settings"])
        self.assertIn("ExampleFont", options["en"])

    def test_local_fonts_do_not_use_google_and_paths_are_allowlisted(self):
        css = self.typography.typography_style(fonts={"ar":"ExampleFont","en":"ExampleFont"})
        self.assertIn("/assets/qorg/fonts/ExampleFont-400-latin.woff2", css)
        self.assertIn("unicode-range:U+0000-024F", css)
        self.assertNotIn("fonts.googleapis.com", css)
        self.assertNotIn("BadFont", self.typography.packaged_font_faces())

    def test_dynamic_font_options_are_persistable_and_sanitized(self):
        schema = json.loads((ROOT/"qorg/doctype/managed_print_format_rule/managed_print_format_rule.json").read_text())
        fields = {field["fieldname"]:field for field in schema["fields"]}
        for name in ("qorg_print_font_ar","qorg_print_font_en"):
            self.assertEqual(fields[name]["fieldtype"], "Select")
        integration = (ROOT/"qorg/project_management/print_settings_integration.py").read_text()
        self.assertIn("sync_print_font_options()", integration)
        self.assertIn('frappe.db.set_value("Custom Field", custom, "options", options', integration)
        self.assertTrue(self.typography.is_valid_font_family("Noto Sans Arabic"))
        self.assertFalse(self.typography.is_valid_font_family("Arial; color:red"))

    def test_rule_precedence_and_idempotence(self):
        self.settings["qorg_rules"] = [
            Row(enabled=1,document_type="Task",target_print_format="",idx=1,qorg_print_font_en="Arial"),
            Row(enabled=1,document_type="Task",target_print_format="Custom",idx=2,qorg_print_font_en="ExampleFont")
        ]
        self.assertEqual(self.typography.resolve_fonts("Task","Custom")["en"],"ExampleFont")
        self.assertEqual(self.typography.resolve_fonts("Task","Standard")["en"],"Arial")
        first = self.typography.inject_typography("<div>Print</div>","Task","Custom")
        self.assertEqual(first,self.typography.inject_typography(first,"Task","Custom"))

    def test_numbering_exact_generic_and_global_rules(self):
        self.settings.update(qorg_enable_browser_page_numbers=1,
                             qorg_default_page_number_first_page=1,
                             qorg_default_page_number_position="Bottom Right",
                             qorg_default_page_number_anchor="Above Footer",
                             qorg_default_page_number_font_size=12)
        self.settings["qorg_rules"] = [
            Row(enabled=1, document_type="Task", target_print_format="", idx=1,
                page_number_mode="Hide"),
            Row(enabled=1, document_type="Task", target_print_format="Custom", idx=2,
                page_number_mode="Show", page_number_position="Top Left",
                page_number_first_page="No", page_number_language="Arabic",
                position_adjustment_mode="Custom", offset_unit="%", horizontal_offset=99,
                vertical_offset=-99, safe_edge_margin=0),
            Row(enabled=0, document_type="Task", target_print_format="Standard", idx=3,
                page_number_mode="Show"),
        ]
        service = self.load("browser_page_numbering")
        exact = service.get_effective_settings("Task", "Custom")
        self.assertTrue(exact["enabled"])
        self.assertEqual(exact["position"], "Top Left")
        self.assertEqual(exact["anchor"], "Automatic")
        self.assertFalse(exact["show_first_page"])
        self.assertEqual(exact["language"], "Arabic")
        self.assertEqual((exact["horizontal_offset"], exact["vertical_offset"], exact["safe_edge_margin"]),
                         (20, -20, 0))
        self.assertEqual(exact["font_size"], 12)
        self.assertEqual(service.get_effective_settings("Task"), exact, "default format must resolve exact rule")
        self.assertFalse(service.get_effective_settings("Task", "Standard")["enabled"])
        fallback = service.get_effective_settings("Employee", "Standard")
        self.assertTrue(fallback["enabled"])
        self.assertTrue(fallback["show_first_page"])
        self.assertEqual(fallback["position"], "Bottom Right")
        self.assertEqual(fallback["anchor"], "Above Footer")

    def test_repeat_policy_is_live_and_independent_of_numbering(self):
        service = self.load("browser_page_numbering")
        self.settings.update(repeat_header_footer=1, qorg_enable_browser_page_numbers=0)
        self.settings["qorg_rules"] = [Row(enabled=1, document_type="Task",
            target_print_format="Custom", page_number_mode="Hide")]
        policy = service.get_effective_settings("Task", "Custom")
        self.assertTrue(policy["repeat_header_footer"])
        self.assertFalse(policy["enabled"])
        self.settings["repeat_header_footer"] = 0
        self.assertFalse(service.get_effective_settings("Task", "Custom")["repeat_header_footer"])
        self.settings["qorg_enable_browser_page_numbers"] = 1
        self.assertFalse(service.get_effective_settings("Task", "Custom")["repeat_header_footer"])

    def test_all_page_geometry_settings_and_row_overrides(self):
        service = self.load("browser_page_numbering")
        self.settings.update(qorg_enable_browser_page_numbers=1,
            qorg_default_page_number_position="Top Center",
            qorg_default_page_number_anchor="Below Header",
            qorg_default_page_number_format="Number of Total",
            qorg_default_page_number_language="English",
            qorg_default_page_number_font_size=21,
            qorg_default_page_number_first_page=1,
            qorg_default_offset_unit="mm",
            qorg_default_horizontal_offset=-7,
            qorg_default_vertical_offset=8,
            qorg_default_safe_edge_margin=0,
            qorg_default_footer_reserve_height=19,
            qorg_default_page_number_footer_gap=0,
            qorg_default_page_size="Custom",
            qorg_default_page_orientation="Landscape",
            qorg_default_page_top_margin=17,
            qorg_default_page_bottom_margin=23,
            qorg_default_printable_page_height=190, pdf_page_width=270)
        base = service.get_effective_settings("Employee", "Standard")
        expected = dict(enabled=True, position="Top Center", anchor="Below Header",
            format="Number of Total", language="English", font_size=21, show_first_page=True,
            offset_unit="mm", horizontal_offset=-7, vertical_offset=8, safe_edge_margin=0,
            footer_reserve_height=19, footer_gap=0, page_size="Custom", page_orientation="Landscape",
            page_top_margin=17, page_bottom_margin=23, custom_page_width=270, printable_page_height=190)
        self.assertEqual({key: base[key] for key in expected}, expected)
        self.settings["qorg_rules"] = [Row(enabled=1, document_type="Task",
            target_print_format="Custom", page_number_mode="Show", page_number_position="Bottom Left",
            page_number_anchor="Above Footer", page_number_format="Page Number",
            page_number_language="Arabic", page_number_font_size=18, page_number_first_page="No",
            position_adjustment_mode="Custom", offset_unit="%", horizontal_offset=4, vertical_offset=-3,
            safe_edge_margin=5, page_container_selector=".custom-sheet",
            page_break_interpretation="Each Page Break Is a Page Container")]
        result = service.get_effective_settings("Task", "Custom")
        overrides = dict(position="Bottom Left", anchor="Above Footer", format="Page Number",
            language="Arabic", font_size=18, show_first_page=False, offset_unit="%",
            horizontal_offset=4, vertical_offset=-3, safe_edge_margin=5,
            selector=".custom-sheet", interpretation="Each Page Break Is a Page Container")
        self.assertEqual({key: result[key] for key in overrides}, overrides)
        self.assertEqual(result["footer_reserve_height"], 19)
        self.assertEqual(result["page_top_margin"], 17)
