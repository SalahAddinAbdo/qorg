"""Presentation policy tests independent of the site and native form engine."""
from qorg.tests.test_qorg143_remediation import load, ROOT
from qorg.tests.test_qorg143_security_remediation import Base


class WebPresentationTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load("qorg.qorg.people_and_opportunities.web_form_presentation",
                      "people_and_opportunities/web_form_presentation.py")

    def test_standard_opt_out_and_global_disable(self):
        self.assertEqual(self.m.resolve_presentation(
            {"qorg_web_form_design_mode": "Standard Frappe Design"},
            {"qorg_enable_enhanced_web_form_design": 1}), {"enhanced": False})
        self.assertEqual(self.m.resolve_presentation(
            {}, {"qorg_enable_enhanced_web_form_design": 0}), {"enhanced": False})
        self.assertTrue(self.m.resolve_presentation(
            {"qorg_web_form_design_mode": "Enhanced Design"},
            {"qorg_enable_enhanced_web_form_design": 0})["enhanced"])

    def test_width_and_overrides_are_effective(self):
        result = self.m.resolve_presentation(
            {"qorg_web_form_max_content_width_override": 1400,
             "qorg_web_form_sticky_actions_mode": "Disable",
             "qorg_web_form_child_name_mode": "Show",
             "qorg_web_form_header_style_override": "Standard"},
            {"qorg_web_form_max_content_width": 900,
             "qorg_web_form_sticky_actions": 1, "qorg_web_form_hide_child_row_name": 1})
        self.assertEqual(result["width"], 1400)
        self.assertFalse(result["sticky"] or result["hide_child_name"] or result["hero"])

    def test_invalid_width_falls_back_and_zero_inherits(self):
        for value in (0, 400, 1800, -1):
            result = self.m.resolve_presentation(
                {"qorg_web_form_max_content_width_override": value},
                {"qorg_web_form_max_content_width": 960})
            self.assertEqual(result["width"], 960)

    def test_brand_override_is_explicit_and_validated(self):
        site = {"qorg_web_form_use_company_branding": 0, "qorg_web_form_default_company": "A"}
        self.assertIsNone(self.m.resolve_presentation({}, site)["company"])
        self.assertEqual(self.m.resolve_presentation(
            {"qorg_web_form_branding_company": "B"}, site)["company"], "B")
        self.assertIsNone(self.m._hex("#fff;display:none"))
        self.assertEqual(self.m._hex("#123456"), "#123456")
        self.assertEqual(self.m._contrast_text("#ffffff"), "#000000")
        self.assertEqual(self.m._contrast_text("#000000"), "#ffffff")

    def test_form_navigation_and_select_are_not_replaced(self):
        public = ROOT / "public"
        hooks = (ROOT / "hooks.py").read_text()
        self.assertNotIn("portal_step_experience.js", hooks)
        self.assertIn(".web-form-container, .web-list-container", (public / "js/qorg_web_select.js").read_text())
        self.assertNotIn("web_experience_v2.css", hooks.split("web_include_css", 1)[0])
        self.assertIn("web_experience_v2.css", hooks.split("web_include_css", 1)[1])
        css = (public / "css/procurement_portal.css").read_text()
        self.assertNotIn(".web-form-wrapper", css)

    def test_provisioning_resolves_duplicate_fields_once_in_dependency_order(self):
        import ast
        import json
        from pathlib import Path
        path = ROOT / "qorg/people_and_opportunities/web_form_provisioning.py"
        node = next(n for n in ast.parse(path.read_text()).body
                    if isinstance(n, ast.FunctionDef) and n.name == "merged_web_form_custom_fields")
        env = {"Path": Path, "json": json, "__file__": str(path)}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), env)
        fields = env["merged_web_form_custom_fields"]()
        for doctype, rows in fields.items():
            names = [row["fieldname"] for row in rows]
            self.assertEqual(len(names), len(set(names)), doctype)
            for row in rows:
                if row.get("insert_after") in names:
                    self.assertLess(names.index(row["insert_after"]), names.index(row["fieldname"]))
        managed = {row["fieldname"]: row for row in fields["Web Form"]}
        self.assertEqual(managed["qorg_apply_managed_web_form_design"]["hidden"], 1)
