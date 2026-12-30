"""Account-bound portal requests and protected managed form regression tests."""
from types import SimpleNamespace
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_security_remediation import Base, Denied, Doc
from qorg.tests.test_qorg143_remediation import load


class WebPortalRequestTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load("qorg.qorg.people_and_opportunities.web_form_request_security",
                      "people_and_opportunities/web_form_request_security.py")
        self.m.is_website_user = Mock(return_value=True)
        self.m.owns_reference = Mock(return_value=True)
        self.form = SimpleNamespace(route="participation-application", doc_type="Participation Application")
        self.f.get_doc.return_value = self.form
        self.request = Doc(owner="alice", web_form="form", key="key", expires_on="2026-12-30",
                           web_form_values="{}", doc_values="{}", references=[])
        self.request.get_doc_before_save = Mock(return_value=None)
        self.f.ValidationError = Denied

    def test_owner_and_native_child_reference(self):
        self.request.references = [SimpleNamespace(link_doctype="Participation Application", link_name="A")]
        self.m.validate_web_form_request(self.request)
        self.m.owns_reference.assert_called_once_with("Participation Application", "A")
        self.m.owns_reference.return_value = False
        with self.assertRaises(Denied):
            self.m.validate_web_form_request(self.request)

    def test_cross_account_key_and_wrong_doctype_denied(self):
        self.request.owner = "bob"
        with self.assertRaises(Denied):
            self.m.validate_web_form_request(self.request)
        self.request.owner = "alice"
        self.request.references = [SimpleNamespace(link_doctype="Job Applicant", link_name="J")]
        with self.assertRaises(Denied):
            self.m.validate_web_form_request(self.request)

    def test_expired_request_and_replaced_seed_denied(self):
        self.request.expires_on = "2026-12-25"
        with self.assertRaises(Denied):
            self.m.validate_web_form_request(self.request)
        self.request.expires_on = "2026-12-30"
        previous = Doc(owner="alice", web_form="form", key="key", expires_on="2026-12-30",
                       web_form_values="{}", doc_values='{"opportunity":"other"}', references=[])
        self.request.get_doc_before_save.return_value = previous
        with self.assertRaises(Denied):
            self.m.validate_web_form_request(self.request)

    def test_native_form_not_managed(self):
        self.form.route = "other-form"
        self.request.owner = "bob"
        self.m.validate_web_form_request(self.request)

    def test_mixin_denies_cross_account_even_desk_user(self):
        class Native:
            def get_web_form_request(self, *args, **kwargs):
                return self.request
        class Form(self.m.ManagedPortalWebFormMixin, Native):
            route = "participation-application"
            doc_type = "Participation Application"
            key_required = 1
        form = Form()
        form.request = self.request
        self.m.is_website_user.return_value = False
        self.request.owner = "bob"
        with self.assertRaises(Denied):
            form.get_web_form_request("key")


class ProfileLifecycleTests(Base):
    def setUp(self):
        super().setUp()
        from qorg.tests.test_qorg143_remediation import ROOT
        import ast
        import sys
        from types import ModuleType
        path = ROOT / "qorg/people_and_opportunities/web_form_services.py"
        nodes = [n for n in ast.parse(path.read_text()).body
                 if isinstance(n, ast.FunctionDef) and n.name in
                 {"validate_external_person_portal_access", "_set", "_maintain_lock_audit"}]
        self.config = SimpleNamespace(allow_profile_web_update=1)
        settings = ModuleType("qorg.qorg.people_and_opportunities.settings")
        settings.settings = lambda: self.config
        patcher = patch.dict(sys.modules, {settings.__name__: settings})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.env = {"frappe": self.f, "_": self.f._, "cint": self.u.cint,
                    "now_datetime": self.u.now_datetime, "_is_website_user": lambda: True}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), self.env)
        self.validate = self.env["validate_external_person_portal_access"]
        self.fields = ("user", "primary_email", "source", "person_status", "allow_portal_editing",
                       "identity_verification_status", "payment_details_verified")

    def new_profile(self, consent=1):
        doc = Doc(self.fields, user="other", first_name="  CI ", last_name="Profile",
                  full_name="Forged", privacy_consent=consent,
                  identity_verification_status="Verified", payment_details_verified=1)
        doc.is_new.return_value = True
        self.f.db.get_value.side_effect = ["alice", None]
        return doc

    def test_new_identity_name_and_consent_are_server_owned(self):
        doc = self.new_profile()
        self.validate(doc)
        self.assertEqual(doc.user, "alice")
        self.assertEqual(doc.primary_email, "alice")
        self.assertEqual(doc.full_name, "CI Profile")
        self.assertEqual(doc.source, "Portal Registration")
        self.assertEqual(doc.identity_verification_status, "Not Verified")
        self.assertEqual(doc.payment_details_verified, 0)
        self.assertEqual(doc.privacy_consent_source, "Portal")

    def test_rejects_missing_consent_and_duplicate(self):
        with self.assertRaises(Denied):
            self.validate(self.new_profile(consent=0))
        doc = self.new_profile()
        self.f.db.get_value.side_effect = ["alice", "existing"]
        with self.assertRaises(Denied):
            self.validate(doc)

    def test_existing_profile_checks_original_owner_and_lock(self):
        old = Doc(self.fields, user="alice", full_name="CI Profile", allow_portal_editing=1,
                  source="Portal Registration", person_status="Active", privacy_consent_on="original")
        doc = Doc(self.fields, user="other", first_name="CI", last_name="Updated", privacy_consent=1)
        doc.get_doc_before_save = Mock(return_value=old)
        self.validate(doc)
        self.assertEqual(doc.user, "alice")
        self.assertEqual(doc.full_name, "CI Updated")
        self.assertEqual(doc.privacy_consent_on, "original")
        old.allow_portal_editing = 0
        with self.assertRaises(Denied):
            self.validate(doc)
        old.allow_portal_editing = 1
        self.config.allow_profile_web_update = 0
        with self.assertRaises(Denied):
            self.validate(doc)
        self.config.allow_profile_web_update = 1
        old.user = "other"
        with self.assertRaises(Denied):
            self.validate(doc)
