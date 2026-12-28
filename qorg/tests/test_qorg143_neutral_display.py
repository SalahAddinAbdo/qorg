"""Professional display names; legacy technical identities remain stable."""
import ast
import csv
import json
import re
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
BRAND = re.compile(r"(?i)(?<![\w.-])q\s*(?:org|fap)(?![\w.-])")


def catalog(lang):
    with (ROOT / "translations" / f"{lang}.csv").open(encoding="utf-8-sig", newline="") as file:
        return {row[0]: row[1] for row in csv.reader(file) if len(row) >= 2}


class NeutralDisplayTests(TestCase):
    def test_every_branded_doctype_has_bilingual_display_alias(self):
        en, ar = catalog("en"), catalog("ar")
        checked = []
        for path in ROOT.rglob("*.json"):
            if path.parent.name != path.stem:
                continue
            obj = json.loads(path.read_text())
            if not isinstance(obj, dict) or obj.get("doctype") != "DocType":
                continue
            name = obj.get("name", "")
            if BRAND.search(name):
                checked.append(name)
                self.assertIn(name, en)
                self.assertIn(name, ar)
                self.assertFalse(BRAND.search(en[name]), name)
                self.assertFalse(BRAND.search(ar[name]), name)
        self.assertEqual(len(checked), 14)
        self.assertIn("QOrg Contract Type", checked)

    def test_legacy_display_aliases_neutral_in_both_catalogs(self):
        en, ar = catalog("en"), catalog("ar")
        for source, translated in en.items():
            self.assertFalse(BRAND.search(translated), source)
            self.assertIn(source, ar)
            self.assertFalse(BRAND.search(ar[source]), source)

    def test_exact_neutral_report_and_legacy_settings_defaults(self):
        report = ROOT / "qorg/report/enhanced_general_ledger/enhanced_general_ledger.js"
        self.assertIn('__("Report Layouts")', report.read_text())
        self.assertIn('__("Reset Analytical Filters")', report.read_text())
        schema = json.loads((ROOT / "qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.json").read_text())
        by_name = {f["fieldname"]: f for f in schema["fields"]}
        self.assertEqual(by_name["login_visual_title"]["default"], "Enterprise Management")
        self.assertEqual(by_name["login_footer_text"]["default"], "Enterprise Management Platform")
        source = (ROOT / "qorg/design_system/provisioning.py").read_text()
        fields = next(ast.literal_eval(n.value) for n in ast.parse(source).body
                      if isinstance(n, ast.Assign) and n.targets[0].id == "LOGIN_DEFAULT_FIELDS")
        self.assertTrue(all(by_name[key].get("default") is not None for key in fields))
        self.assertIn("field.default", source)

    def test_references_and_select_values_remain_technical(self):
        schema = json.loads((ROOT / "qorg/doctype/qorg_contract_type/qorg_contract_type.json").read_text())
        self.assertEqual(schema["name"], "QOrg Contract Type")
        self.assertIn("QOrg Contract Allowed Party", [field.get("options") for field in schema["fields"]])
        self.assertIn("QOrg Standard", catalog("en"))
