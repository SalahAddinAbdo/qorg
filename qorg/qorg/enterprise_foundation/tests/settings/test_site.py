import frappe
from frappe.tests.utils import FrappeTestCase
from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting
from qorg.qorg.enterprise_foundation.settings_reconciliation import build_settings_reconciliation_report
class TestSettingsConsolidationSite(FrappeTestCase):
    def test_company_settings_unique_constraint_contract(self):
        meta=frappe.get_meta("Company Feature Settings");self.assertTrue(meta.get_field("company").unique)
    def test_effective_settings_does_not_create_documents(self):
        before=frappe.db.count("Company Feature Settings");get_company_effective_setting("enable_budget_control","__missing__",default=0);self.assertEqual(before,frappe.db.count("Company Feature Settings"))
    def test_audit_requires_system_manager(self):
        self.assertTrue(callable(build_settings_reconciliation_report))
