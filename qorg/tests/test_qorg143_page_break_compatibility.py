"""Regression tests for the optional upstream page-break compatibility guard."""
import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1] / "qorg" / "printing"
BANK = "Bank Transaction Rule Accounts"
NORMAL = "Sales Invoice Item"
MODULE = "qorg.qorg.printing.page_break_provisioning"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def meta(**fields):
    return SimpleNamespace(fields=list(fields.values()), get_field=fields.get)


def field(fieldtype, options=None, **kwargs):
    return SimpleNamespace(fieldtype=fieldtype, options=options, **kwargs)


def bank_meta(pointer_options="Party Type", existing=None):
    fields = {"party": field("Dynamic Link", "party_type"),
              "party_type": field("Link", pointer_options)}
    if existing:
        fields["page_break"] = existing
    return meta(**fields)


class PageBreakCompatibilityTests(TestCase):
    def setUp(self):
        self.frappe = ModuleType("frappe")
        self.frappe.db = Mock()
        self.frappe.db.exists.return_value = False
        self.frappe.logger = Mock()
        self.frappe.get_all = Mock(return_value=[
            SimpleNamespace(name=BANK, module="Accounts"),
            SimpleNamespace(name=NORMAL, module="Accounts"),
        ])
        self.writer = Mock()
        provisioner = ModuleType("qorg.qorg.enterprise_foundation.idempotent_provisioning")
        provisioner.create_custom_fields_if_changed = self.writer
        self.modules = patch.dict(sys.modules, {"frappe": self.frappe, provisioner.__name__: provisioner})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.module = load(MODULE, ROOT / "page_break_provisioning.py")
        self.frappe.get_meta = Mock(side_effect=lambda dt: bank_meta() if dt == BANK else meta())

    def test_known_upstream_conflict_defers_only_optional_field(self):
        result = self.module.provision_printable_child_row_page_breaks()
        self.assertEqual(result["excluded"], [BANK])
        self.assertEqual(result["conflicts"][0]["reason"], "upstream_dynamic_link_pointer")
        self.assertEqual(result["created_or_updated"], [NORMAL])
        self.assertEqual(self.writer.call_count, 1)
        definitions = self.writer.call_args.args[0]
        self.assertEqual(list(definitions), [NORMAL])
        self.assertEqual(definitions[NORMAL][0]["fieldname"], "page_break")
        self.frappe.logger.return_value.warning.assert_called_once()
        self.frappe.db.set_value.assert_not_called()

    def test_corrected_upstream_metadata_resumes_normal_provisioning(self):
        self.frappe.get_meta.side_effect = lambda dt: bank_meta("DocType") if dt == BANK else meta()
        result = self.module.provision_printable_child_row_page_breaks()
        self.assertEqual(result["excluded"], [])
        self.assertEqual(result["created_or_updated"], [BANK, NORMAL])
        self.assertEqual(self.writer.call_count, 2)
        self.frappe.logger.return_value.warning.assert_not_called()

    def test_existing_custom_field_is_preserved_not_updated_or_removed(self):
        self.frappe.db.exists.return_value = True
        old = field("Check")
        self.frappe.get_meta.side_effect = lambda dt: bank_meta(existing=old) if dt == BANK else meta()
        result = self.module.provision_printable_child_row_page_breaks()
        self.assertEqual(result["excluded"], [BANK])
        self.assertEqual(list(self.writer.call_args.args[0]), [NORMAL])
        self.frappe.db.set_value.assert_not_called()
        self.frappe.db.delete.assert_not_called()

    def test_hrms_optional_lending_is_deferred_and_resumes_when_installed(self):
        doctype = "Salary Slip Loan"
        self.frappe.get_all.return_value = [SimpleNamespace(name=doctype, module="Payroll")]
        self.frappe.get_meta.side_effect = None
        self.frappe.get_meta.return_value = meta(loan=field("Link", "Loan"),
            loan_repayment_entry=field("Link", "Loan Repayment"))
        result = self.module.provision_printable_child_row_page_breaks()
        self.assertEqual(result["excluded"], [doctype])
        self.assertEqual(result["conflicts"][0]["target"], "Loan")
        self.writer.assert_not_called()
        self.frappe.db.exists.side_effect = lambda dt, name: dt == "DocType"
        result = self.module.provision_printable_child_row_page_breaks()
        self.assertEqual(result["created_or_updated"], [doctype])
        self.writer.assert_called_once()

    def test_lending_guard_does_not_hide_unrelated_missing_link(self):
        self.assertIsNone(self.module.page_break_compatibility_issue(
            "Salary Slip Loan", meta(other=field("Link", "Other"))))
        self.assertIsNone(self.module.page_break_compatibility_issue(
            NORMAL, meta(loan=field("Link", "Loan"))))

    def test_other_validation_errors_are_not_swallowed(self):
        self.writer.side_effect = ValueError("unrelated validation error")
        with self.assertRaisesRegex(ValueError, "unrelated validation error"):
            self.module.provision_printable_child_row_page_breaks()

    def test_no_global_exemption_for_other_models_or_changed_metadata(self):
        self.assertIsNone(self.module.page_break_compatibility_issue(NORMAL, bank_meta()))
        self.assertIsNone(self.module.page_break_compatibility_issue(BANK, bank_meta("Other DocType")))
        self.assertIsNone(self.module.page_break_compatibility_issue(BANK, meta()))

    def test_audit_reports_exception_without_hiding_other_missing_fields(self):
        template_audit = ModuleType("qorg.qorg.printing.jinja_audit")
        template_audit.audit_email_templates = lambda: {"failed": []}
        self.frappe.get_all.return_value = [
            SimpleNamespace(name=BANK,module="Accounts",istable=1),
            SimpleNamespace(name=NORMAL,module="Accounts",istable=1),
        ]
        with patch.dict(sys.modules, {template_audit.__name__: template_audit}):
            audit = load("qorg.qorg.printing.enterprise_integration_audit", ROOT/"enterprise_integration_audit.py")
            result = audit.audit_enterprise_forms()
        self.assertEqual([x["doctype"] for x in result["page_break_compatibility_exceptions"]], [BANK])
        self.assertEqual([x["doctype"] for x in result["page_break_missing"]], [NORMAL])
        self.assertFalse(result["passed"])
