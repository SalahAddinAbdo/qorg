"""Regression coverage for native Web Form presentation and secure route entry."""
import sys
import unittest
from types import ModuleType
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_remediation import Record, fake_frappe, load

PREFIX = "qorg.qorg.people_and_opportunities."
FOLDER = "people_and_opportunities/"


class WebPresentationTests(unittest.TestCase):
    def setUp(self):
        self.frappe, utils = fake_frappe()
        self.frappe.form_dict = Record()
        self.settings = Record()
        self.frappe.get_single = Mock(return_value=self.settings)
        notice = ModuleType(PREFIX + "settings")
        notice.settings = lambda: Record(privacy_notice="Configured privacy notice")
        self.modules = patch.dict(sys.modules, {"frappe": self.frappe, "frappe.utils": utils,
                                                 PREFIX + "settings": notice})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.presentation = load(PREFIX + "web_form_presentation", FOLDER + "web_form_presentation.py")

    def test_global_and_local_design_modes(self):
        self.settings.update(qorg_enable_enhanced_web_form_design=0)
        self.assertEqual(self.presentation.resolve_presentation(Record(), self.settings), {"enhanced": False})
        self.assertTrue(self.presentation.resolve_presentation(
            Record(qorg_web_form_design_mode="Enhanced Design"), self.settings)["enhanced"])
        self.settings.update(qorg_enable_enhanced_web_form_design=1)
        self.assertEqual(self.presentation.resolve_presentation(
            Record(qorg_web_form_design_mode="Standard Frappe Design"), self.settings), {"enhanced": False})

    def test_local_overrides_and_bounds(self):
        self.settings.update(qorg_web_form_max_content_width=1100, qorg_web_form_sticky_actions=1,
                             qorg_web_form_hide_child_row_name=1)
        config = self.presentation.resolve_presentation(Record(
            qorg_web_form_max_content_width_override=980, qorg_web_form_header_style_override="Standard",
            qorg_web_form_sticky_actions_mode="Disable", qorg_web_form_child_name_mode="Show", show_sidebar=1),
            self.settings)
        self.assertEqual(config["width"], 980)
        self.assertFalse(config["hero"])
        self.assertFalse(config["sticky"])
        self.assertFalse(config["hide_child_name"])
        self.assertTrue(config["sidebar"])
        self.assertEqual(self.presentation.resolve_presentation(
            Record(qorg_web_form_max_content_width_override=4000), self.settings)["width"], 1100)

    def test_privacy_override_and_list(self):
        form = Record(route="external-profile-form")
        self.settings["qorg_web_form_show_privacy_notice"] = 0
        self.assertNotIn("privacy_notice", self.presentation.presentation_for_form(form))
        form["qorg_web_form_privacy_notice_mode"] = "Show"
        self.assertEqual(self.presentation.presentation_for_form(form)["privacy_notice"], "Configured privacy notice")
        self.assertNotIn("privacy_notice", self.presentation.presentation_for_form(form, is_list=True))
        form["qorg_web_form_privacy_notice_mode"] = "Hide"
        self.settings["qorg_web_form_show_privacy_notice"] = 1
        self.assertNotIn("privacy_notice", self.presentation.presentation_for_form(form))

    def test_native_container_preserved(self):
        class Native(Record):
            def get_context(self, context):
                context.web_form_doc = {}
                context.web_form_doc["native"] = True
                context.full_width = True
        class Form(self.presentation.WebFormPresentationMixin, Native):
            pass
        from types import SimpleNamespace
        class Context(SimpleNamespace):
            def get(self, field):
                return getattr(self, field, None)
        context = Context()
        Form(route="supplier-registration").get_context(context)
        self.assertFalse(context.full_width)
        self.assertTrue(context.web_form_doc["native"])


class Redirect(Exception):
    pass


class ManagedRouteTests(unittest.TestCase):
    def setUp(self):
        frappe, utils = fake_frappe()
        frappe._ = lambda value: value
        frappe.session = Record(user="person@example.com")
        frappe.form_dict = Record()
        frappe.redirect = Mock(side_effect=Redirect)
        utils.get_datetime = lambda value: value
        utils.now_datetime = lambda: None
        ownership = ModuleType(PREFIX + "portal_ownership")
        ownership.is_website_user = lambda: True
        ownership.portal_owned_reference = lambda *args: False
        self.modules = patch.dict(sys.modules, {"frappe": frappe, "frappe.utils": utils,
                                                PREFIX + "portal_ownership": ownership})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.frappe = frappe
        module = load(PREFIX + "web_form_request_security", FOLDER + "web_form_request_security.py")
        class Native:
            def get_context(self, context):
                return "native"
            def has_web_form_permission(self, *args):
                return False
        class Form(module.ManagedPortalWebFormMixin, Native):
            route = "employment-application"
            doc_type = "Job Applicant"
            apply_document_permissions = False
            allow_edit = True
        self.form = Form()

    def test_legacy_routes_do_not_bypass_request_validation(self):
        for fields, target in (
            ({}, "/my-applications"),
            ({"is_new": True}, "/opportunities"),
            ({"is_new": True, "opportunity": "OP 1"}, "start_employment_application?opportunity=OP%201"),
            ({"name": "APP-1"}, "open_employment_application?application=APP-1"),
        ):
            self.frappe.form_dict = Record(fields)
            with self.assertRaises(Redirect):
                self.form.get_context({})
            self.assertTrue(self.frappe.redirect.call_args.args[0].endswith(target))
        self.frappe.form_dict = Record(web_form_request_key="untrusted-key")
        self.assertEqual(self.form.get_context({}), "native")

    def test_managed_records_reject_other_users_and_respect_explicit_permissions(self):
        self.assertFalse(self.form.has_web_form_permission("Job Applicant", "OTHER"))
        self.form.route = "external-profile-form"
        self.form.doc_type = "External Person"
        self.frappe.db.get_value.return_value = self.frappe.session.user
        self.assertTrue(self.form.has_web_form_permission("External Person", "OWN"))
        self.assertTrue(self.form.has_web_form_permission("External Person", "OWN", "write"))
        self.assertFalse(self.form.has_web_form_permission("External Person", "OWN", "delete"))
        self.form.apply_document_permissions = True
        self.assertFalse(self.form.has_web_form_permission("External Person", "OWN"))

    def test_guest_redirects_to_login(self):
        self.frappe.session.user = "Guest"
        with self.assertRaises(Redirect):
            self.form.get_context({})
        self.assertEqual(self.frappe.redirect.call_args.args[0], "/login?redirect-to=%2Femployment-application")

"""Presentation policy tests independent of the site and native form engine."""
from qorg.tests.test_qorg143_remediation import load, ROOT
from qorg.tests.test_qorg143_security_remediation import Base


class ExistingWebPresentationTests(Base):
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

    def test_form_navigation_and_native_select_contract(self):
        public = ROOT / "public"
        hooks = (ROOT / "hooks.py").read_text()
        self.assertNotIn("portal_step_experience.js", hooks)
        select_js = (public / "js/qorg_web_select.js").read_text()
        self.assertIn("select.selectedIndex = index", select_js)
        self.assertIn("select.dispatchEvent(new Event(\'change\'", select_js)
        self.assertIn("select-change.qorgWebSelect", select_js)
        self.assertNotIn(".web-form-container, .web-list-container", select_js)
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



class WebControlScopeTests(unittest.TestCase):
    def test_web_controls_keep_specialized_surfaces_website_only(self):
        css = (ROOT / "public/css/qorg_field_controls.css").read_text()
        marker = "/* Native Web Form controls not covered"
        self.assertIn(marker, css)
        specialized = css.split(marker, 1)[1]
        for selector in (".datepicker", ".multiselect-list", ".ql-toolbar", ".attached-file",
                         ".form-grid", ".modal-content", "file-selector-button", "[readonly]"):
            self.assertIn(selector, specialized)
        import re
        for selectors in re.findall(r"([^{}]+)\{[^{}]*\}", re.sub(r"/\*.*?\*/", "", specialized, flags=re.S)):
            # Every rule in the extension must have an explicit Web scope.
            self.assertIn('html[data-qorg-scope="web"][data-qorg-theme-runtime="1"]', selectors)
        self.assertNotIn('padding-inline: 38px 12px', css)
        self.assertNotIn('inset-inline-start: 12px !important', css)

    def test_web_scope_prefers_native_web_markers_over_generic_sidebar(self):
        js = (ROOT / "public/js/qorg_theme_runtime.js").read_text()
        scope = js.split("function resolveScope()", 1)[1].split("function syncRuntimeScope", 1)[0]
        self.assertLess(scope.index('if (deskPath)'), scope.index('data-doctype="Web Form"'))
        self.assertLess(scope.index('data-doctype="Web Form"'), scope.index('return hasDeskShell()'))
        self.assertIn('const deskMounted = resolveScope() === "desk"', js)
