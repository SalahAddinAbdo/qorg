"""Professional model identities; legacy translations remain compatible."""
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
    def test_canonical_doctypes_physically_renamed(self):
        en, ar = catalog("en"), catalog("ar")
        migration = ROOT / "qorg/patches/v6_16/rename_professional_models.py"
        mapping = next(ast.literal_eval(n.value) for n in ast.parse(migration.read_text()).body
                       if isinstance(n, ast.Assign) and n.targets[0].id == "MODEL_RENAMES")
        self.assertEqual(len(mapping), 14)
        for old, new in mapping:
            slug = new.lower().replace(" ", "_")
            path = ROOT / "qorg/doctype" / slug
            meta = json.loads((path / f"{slug}.json").read_text())
            self.assertEqual(meta["name"], new)
            self.assertFalse(BRAND.search(new))
            self.assertFalse((ROOT / "qorg/doctype" / old.lower().replace(" ", "_")).exists())
            self.assertEqual(en[old], new)
            self.assertTrue(ar.get(new), new)
            self.assertIn(new.replace(" ", ""), (path / f"{slug}.py").read_text())
        for path in ROOT.rglob("*.json"):
            if path.parent.name != path.stem:
                continue
            obj = json.loads(path.read_text())
            if isinstance(obj, dict) and obj.get("doctype") == "DocType":
                self.assertFalse(BRAND.search(obj["name"]), path)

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
        schema = json.loads((ROOT / "qorg/doctype/design_system_settings/design_system_settings.json").read_text())
        by_name = {f["fieldname"]: f for f in schema["fields"]}
        self.assertEqual(by_name["login_visual_title"]["default"], "Enterprise Management")
        self.assertEqual(by_name["login_footer_text"]["default"], "Enterprise Management Platform")
        source = (ROOT / "qorg/design_system/provisioning.py").read_text()
        fields = next(ast.literal_eval(n.value) for n in ast.parse(source).body
                      if isinstance(n, ast.Assign) and n.targets[0].id == "LOGIN_DEFAULT_FIELDS")
        self.assertTrue(all(by_name[key].get("default") is not None for key in fields))
        self.assertIn("field.default", source)

    def test_references_and_select_values_follow_canonical_names(self):
        schema = json.loads((ROOT / "qorg/doctype/contract_type/contract_type.json").read_text())
        self.assertEqual(schema["name"], "Contract Type")
        self.assertIn("Allowed Contract Party", [field.get("options") for field in schema["fields"]])
        control = json.loads((ROOT / "qorg/doctype/model_control_entry/model_control_entry.json").read_text())
        ownership = next(x for x in control["fields"] if x["fieldname"] == "ownership_type")
        self.assertIn("Extension Standard", ownership["options"].splitlines())
        self.assertNotIn("QOrg Standard", ownership["options"].splitlines())

    def test_field_labels_are_neutral_in_source(self):
        """Check literal field/report labels without renaming technical identifiers."""
        violations = []

        def check(path, label):
            if isinstance(label, str) and BRAND.search(label):
                violations.append(f"{path.relative_to(ROOT)}: {label}")

        def visit(path, value):
            if isinstance(value, dict):
                for key, item in value.items():
                    if key in ("label", "field_label"):
                        check(path, item)
                    visit(path, item)
                if value.get("property") == "label":
                    check(path, value.get("value"))
            elif isinstance(value, list):
                for item in value:
                    visit(path, item)

        for path in ROOT.rglob("*.json"):
            if "tests" not in path.parts:
                visit(path, json.loads(path.read_text(encoding="utf-8")))

        def literal_label(node):
            if isinstance(node, ast.Constant):
                return node.value
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id == "_" and node.args:
                    return literal_label(node.args[0])
            return None

        for path in ROOT.rglob("*.py"):
            if "tests" in path.parts:
                continue
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Dict):
                    for key, item in zip(node.keys, node.values):
                        if isinstance(key, ast.Constant) and key.value in ("label", "field_label"):
                            check(path, literal_label(item))
                elif isinstance(node, ast.keyword) and node.arg in ("label", "field_label"):
                    check(path, literal_label(node.value))

        pattern = re.compile(r'''(?:\b(?:label|field_label)|["'](?:label|field_label)["'])\s*:\s*(?:__\s*\(\s*)?(["'`])([^\r\n]*?)\1''')
        for path in ROOT.rglob("*.js"):
            if "tests" not in path.parts:
                for match in pattern.finditer(path.read_text(encoding="utf-8")):
                    check(path, match.group(2))
        self.assertEqual(violations, [])

    def test_opportunity_defaults_field_label_and_translation(self):
        fields = json.loads((ROOT / "qorg/people_and_opportunities/data/website_settings_custom_fields.json").read_text())["Website Settings"]
        field = next(row for row in fields if row["fieldname"] == "qorg_opportunity_defaults_version")
        self.assertEqual(field["label"], "Opportunity Defaults Version")
        self.assertEqual(catalog("ar")[field["label"]], "إصدار القيم الافتراضية للفرص")
