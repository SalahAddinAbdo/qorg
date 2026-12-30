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
