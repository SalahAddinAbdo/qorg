"""Regression tests of inventory verification guards without Frappe site access."""
from datetime import datetime
from unittest.mock import Mock
from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied
from qorg.tests.test_qorg143_remediation import load


class VerificationTests(Base):
    def setUp(self):
        super().setUp()
        self.u.get_datetime = lambda value: value if isinstance(value, datetime) else datetime.fromisoformat(value)
        self.u.now_datetime = lambda: datetime(2026, 12, 27, 12)
        self.u.flt = lambda value: float(value or 0)
        self.m = load("qorg.qorg.inventory_asset_custody.verification_service", "inventory_asset_custody/verification_service.py")

    def verification(self, **kwargs):
        row = Doc(record_type="Stock Item", item_code="ITEM", book_warehouse="WH", book_qty=5, valuation_rate=2,
                  counted_qty=0, count_confirmed=0, idx=1)
        doc = Doc(company="C", verification_type="Stock", scope="Full Count", cutoff_datetime="2026-12-27 12:00:00",
                  items=[row], docstatus=0, get_doc_before_save=Mock(return_value=None), **kwargs)
        doc.flags = {}
        return doc

    def test_zero_not_counted_until_confirmed(self):
        doc = self.verification()
        self.m.validate_verification(doc)
        self.assertEqual(doc.variance_status, "Not Counted")
        self.assertEqual(doc.get("items")[0].variance_qty, 0)
        doc.get("items")[0].count_confirmed = 1
        self.m.validate_verification(doc)
        self.assertEqual(doc.variance_status, "Variance Found")
        self.assertEqual(doc.get("items")[0].variance_qty, -5)

    def test_confirmed_count_sets_pending_approval(self):
        doc = self.verification(snapshot_locked=1)
        doc.snapshot_digest = self.m.snapshot_hash(doc)
        doc.get_doc_before_save.return_value = Doc(snapshot_locked=1, snapshot_digest=doc.snapshot_digest)
        doc.get("items")[0].count_confirmed = 1
        self.m.validate_verification(doc)
        self.assertEqual(doc.approval_status, "Pending Approval")

    def test_linked_reconciliation_read_uses_permissions(self):
        source = Doc()
        self.f.get_doc.return_value = source
        self.f.get_list = Mock(return_value=[Doc(name="REC", docstatus=1)])
        result = self.m.get_linked_reconciliation("PV")
        source.check_permission.assert_called_once_with("read")
        self.assertEqual(result.name, "REC")
        self.assertEqual(self.f.get_list.call_args.kwargs["filters"]["custom_qorg_physical_verification"], "PV")

    def test_cannot_forge_snapshot(self):
        doc = self.verification(snapshot_locked=1)
        doc.snapshot_digest = self.m.snapshot_hash(doc)
        with self.assertRaises(Denied):
            self.m.validate_verification(doc)

    def test_book_position_cannot_be_modified_after_lock(self):
        doc = self.verification(snapshot_locked=1)
        doc.snapshot_digest = self.m.snapshot_hash(doc)
        doc.get_doc_before_save.return_value = Doc(snapshot_locked=1, snapshot_digest=doc.snapshot_digest)
        doc.get("items")[0].book_qty = 10
        with self.assertRaises(Denied):
            self.m.validate_verification(doc)

    def test_actual_count_does_not_change_digest(self):
        doc = self.verification()
        digest = self.m.snapshot_hash(doc)
        doc.get("items")[0].counted_qty = 4
        doc.get("items")[0].count_confirmed = 1
        self.assertEqual(self.m.snapshot_hash(doc), digest)

    def test_other_company_warehouse_is_not_permitted(self):
        self.f.has_permission = Mock(return_value=True)
        self.f.db.exists.return_value = False
        with self.assertRaises(Denied):
            self.m.validate_scope(Doc(company="C", verification_type="Stock", warehouse="OTHER"))

    def test_existing_draft_reused(self):
        doc = self.verification()
        doc.docstatus = 1
        doc.name = "PV"
        rec = Doc(doctype="Stock Reconciliation", name="REC")
        self.f.get_doc.side_effect = [doc, rec]
        self.f.has_permission = Mock(return_value=True)
        self.f.db.get_value.return_value = "REC"
        self.f.new_doc = Mock()
        self.assertEqual(self.m.create_adjustments("PV"), [{"doctype":"Stock Reconciliation","name":"REC"}])
        self.f.new_doc.assert_not_called()

    def test_linked_reconciliation_blocks_verification_cancel(self):
        self.f.db.exists.return_value = True
        with self.assertRaises(Denied):
            self.m.before_cancel_verification(self.verification())

    def test_stock_project_scope_is_not_silently_ignored(self):
        self.f.has_permission = Mock(return_value=True)
        with self.assertRaises(Denied):
            self.m.validate_scope(Doc(company="C", verification_type="Stock", project="P"))


class ModeTests(Base):
    def test_modes_have_distinct_behavior(self):
        m = load("qorg.qorg.experience.page_modes", "experience/page_modes.py")
        for mode, expected in (("Extend Defaults",(True,True)),("Defaults Only",(True,False)),("Configured Only",(False,True)),("Hide",(False,False))):
            result = m.visibility(mode)
            self.assertEqual((result["native"], result["configured"]), expected)
