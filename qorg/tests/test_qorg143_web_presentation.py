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
        class Form(module.ManagedPortalWebFormMixin, Native):
            route = "employment-application"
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

    def test_guest_redirects_to_login(self):
        self.frappe.session.user = "Guest"
        with self.assertRaises(Redirect):
            self.form.get_context({})
        self.assertEqual(self.frappe.redirect.call_args.args[0], "/login?redirect-to=%2Femployment-application")
