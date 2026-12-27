"""Real Frappe/MariaDB tests for the disposable CI site only."""
import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import now_datetime


class TestRuntimeReadiness(IntegrationTestCase):
    def setUp(self):
        super().setUp()
        if frappe.local.site != "qorg-ci.localhost" or not frappe.conf.get("qorg_isolated_runtime_tests"):
            self.skipTest("Requires the explicitly designated disposable QOrg CI site.")
        frappe.set_user("Administrator")

    def _prepare_stock_company(self):
        company = frappe.db.get_value("Company", {}, "name")
        if not company:
            company = frappe.get_doc({
                "doctype":"Company", "company_name":"QOrg CI Company", "abbr":"QCI",
                "default_currency":"USD", "country":"United States",
            }).insert().name
        for workflow in frappe.get_all("Workflow", filters={"document_type":"Physical Verification","is_active":1}, pluck="name"):
            frappe.db.set_value("Workflow", workflow, "is_active", 0)
        frappe.clear_cache(doctype="Physical Verification")
        return company

    def test_required_schema_after_migrate(self):
        for app in ("frappe", "erpnext", "hrms", "qorg"):
            self.assertIn(app, frappe.get_installed_apps())
        for doctype, field in (
            ("Stock Reconciliation", "custom_qorg_physical_verification"),
            ("Physical Verification", "snapshot_digest"),
            ("Verification Item", "count_confirmed"),
            ("Contract Amendment", "change_contract_value"),
            ("Shared Cost Allocation Rule", "supersession_snapshot"),
        ):
            self.assertTrue(frappe.get_meta(doctype).has_field(field), (doctype, field))
        self.assertFalse(frappe.get_meta("Physical Verification").get_field("items").reqd)

    def test_verification_native_draft_and_submit_guard(self):
        # No production data is copied. Only test records in the disposable site.
        company = self._prepare_stock_company()
        doc = frappe.get_doc({
            "doctype":"Physical Verification", "company":company,
            "verification_type":"Stock", "scope":"Full Count",
        }).insert()
        self.assertEqual(doc.docstatus, 0)
        self.assertEqual(doc.approval_status, "Draft")
        self.assertFalse(doc.get("items"))
        with self.assertRaises(frappe.ValidationError):
            doc.submit()
        doc.reload()
        doc.cutoff_datetime = now_datetime()
        doc.snapshot_locked = 1
        doc.snapshot_digest = "forged"
        with self.assertRaises(frappe.ValidationError):
            doc.save()

    def test_real_page_modes_and_authorized_read(self):
        from qorg.qorg.experience.page_presentation import build_page_presentation
        frappe.db.set_single_value("Experience Settings", "enable_my_work", 1)
        for mode in ("Configured Only", "Hide"):
            frappe.db.set_single_value("Experience Settings", "my_work_page_metrics_mode", mode)
            frappe.clear_cache(doctype="Experience Settings")
            result = build_page_presentation("my-work-center")
            if mode == "Hide":
                self.assertEqual(result["page_items"], [])
            self.assertEqual(result["modes"]["metrics"], mode)
            self.assertTrue(result["my_work_cards_managed"])


    def test_real_workspace_widget_and_direct_rows(self):
        from qorg.qorg.experience.workspace_presentation import get_workspace_presentation
        workspace = "Management Overview"
        self.assertTrue(frappe.db.exists("Workspace", workspace))
        doc = frappe.get_doc("Workspace Presentation", workspace) if frappe.db.exists("Workspace Presentation", workspace) else frappe.new_doc("Workspace Presentation")
        doc.workspace = workspace
        doc.enabled = 1
        doc.set("metrics", [])
        doc.append("metrics", {"label": "CI Task Count", "doctype_name": "Task", "enabled": 1})
        widget = frappe.db.get_value("Widget Definition", {"widget_key": "catalog_tasks_by_status"}, "name")
        self.assertTrue(widget)
        doc.append("metrics", {"label": "CI Task Chart", "widget_definition": widget, "enabled": 1})
        doc.save()
        result = get_workspace_presentation(workspace=workspace)
        self.assertEqual([row["label"] for row in result["page_items"]], ["CI Task Count", "CI Task Chart"])
        self.assertEqual(frappe.db.get_value("Notification", "Supervisor Remark on Employee Task", "value_changed"), "custom_supervisor_remarks")


    def test_native_stock_count_reconciliation_roundtrip(self):
        from qorg.qorg.inventory_asset_custody.verification_service import (
            create_adjustments, get_linked_reconciliation, load_snapshot,
        )
        company = self._prepare_stock_company()
        warehouse = frappe.get_doc({
            "doctype": "Warehouse", "warehouse_name": "QOrg CI Count Warehouse",
            "company": company, "is_group": 0,
        }).insert().name
        item_group = frappe.db.get_value("Item Group", {"is_group": 0}, "name")
        item = frappe.get_doc({
            "doctype": "Item", "item_code": "QORG-CI-COUNT",
            "item_name": "QOrg CI Count Item", "item_group": item_group,
            "stock_uom": "Nos", "is_stock_item": 1,
        }).insert().name
        receipt = frappe.get_doc({
            "doctype": "Stock Entry", "stock_entry_type": "Material Receipt",
            "purpose": "Material Receipt", "company": company,
            "items": [{"item_code": item, "t_warehouse": warehouse,
                       "qty": 5, "basic_rate": 2, "uom": "Nos", "conversion_factor": 1}],
        }).insert()
        receipt.submit()
        filters = {"item_code": item, "warehouse": warehouse}
        self.assertEqual(float(frappe.db.get_value("Bin", filters, "actual_qty")), 5)
        verification = frappe.get_doc({
            "doctype": "Physical Verification", "company": company,
            "verification_type": "Stock", "scope": "Full Count", "warehouse": warehouse,
        }).insert()
        verification = load_snapshot(verification.name)
        self.assertEqual(len(verification.items), 1)
        self.assertEqual(float(verification.items[0].book_qty), 5)
        verification.items[0].counted_qty = 4
        verification.items[0].count_confirmed = 1
        verification.save()
        self.assertEqual(verification.approval_status, "Pending Approval")
        verification.submit()
        first = create_adjustments(verification.name)
        self.assertEqual(first, create_adjustments(verification.name))
        rec = frappe.get_doc("Stock Reconciliation", first[0]["name"])
        self.assertEqual(rec.custom_qorg_physical_verification, verification.name)
        rec.items[0].qty = 3
        with self.assertRaises(frappe.ValidationError):
            rec.save()
        rec.reload()
        rec.submit()
        self.assertEqual(float(frappe.db.get_value("Bin", filters, "actual_qty")), 4)
        self.assertEqual(get_linked_reconciliation(verification.name).docstatus, 1)
        with self.assertRaises(frappe.ValidationError):
            verification.cancel()
        rec.reload()
        rec.cancel()
        self.assertEqual(float(frappe.db.get_value("Bin", filters, "actual_qty")), 5)
        verification.reload()
        verification.cancel()
        self.assertEqual(verification.approval_status, "Cancelled")
