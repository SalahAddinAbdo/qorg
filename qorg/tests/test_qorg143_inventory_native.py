"""Source-level stock and asset safeguards; native CI roundtrip is separate."""
from unittest.mock import Mock, patch
import sys

from qorg.tests.test_qorg143_remediation import load
from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod

INV = "qorg.qorg.inventory_asset_custody"
GATE = "qorg.qorg.enterprise_foundation.feature_gates"


class StockIssueTests(Base):
    def setUp(self):
        super().setUp()
        self.f.db.exists.return_value = False
        with patch.dict(sys.modules, {GATE: mod(GATE, company_gate_enabled=lambda *a: True)}):
            self.m = load(INV+".issue_control", "inventory_asset_custody/issue_control.py")
        self.request = Doc(docstatus=1,status="Submitted",company="C",material_request_type="Material Issue")
        self.item = Doc(parent="MR",item_code="ITEM",stock_uom="Nos",stock_qty=12)
        self.f.db.get_value.side_effect = lambda dt,*a,**k: self.item if dt=="Material Request Item" else self.request
        self.m.issued = Mock(return_value=0)
        self.row = Doc(idx=1,qty=1,transfer_qty=12,stock_uom="Nos",item_code="ITEM",
                       material_request="MR",material_request_item="MR-ROW")
        self.se = Doc(company="C",purpose="Material Issue",name="SE",custom_material_request="MR",items=[self.row])

    def test_submitted_native_request_works_without_workflow(self):
        self.m.validate_stock_entry(self.se)
        self.request.status="Issued"
        self.m.validate_stock_entry(self.se)

    def test_draft_and_stopped_request_rejected(self):
        self.request.docstatus=0
        with self.assertRaises(Denied): self.m.validate_stock_entry(self.se)
        self.request.docstatus=1
        self.request.status="Stopped"
        with self.assertRaises(Denied): self.m.validate_stock_entry(self.se)

    def test_stock_uom_and_current_duplicate_rows_aggregated(self):
        self.row.transfer_qty=7
        self.se.items=[self.row,self.row]
        with self.assertRaises(Denied): self.m.validate_stock_entry(self.se)
        self.se.items=[self.row]
        self.m.issued.return_value=6
        with self.assertRaises(Denied): self.m.validate_stock_entry(self.se)

    def test_return_is_bounded_in_stock_units_and_source_row(self):
        self.se.purpose="Material Receipt"
        self.se.custom_return_against_stock_entry="ORIGINAL"
        self.row.material_request=None
        self.row.material_request_item=None
        self.row.transfer_qty=5
        source=Doc(docstatus=1,company="C",purpose="Material Issue")
        self.f.get_doc.return_value=source
        self.m._original_detail=Mock(return_value=Doc(name="SRC",item_code="ITEM",stock_uom="Nos",transfer_qty=12))
        self.f.db.sql.return_value=[(7,)]
        self.m.validate_stock_entry(self.se)
        self.row.transfer_qty=6
        with self.assertRaises(Denied): self.m.validate_stock_entry(self.se)

    def test_cancellation_requires_unwinding_return(self):
        self.f.db.exists.side_effect=lambda dt,*a: dt=="Stock Entry"
        with self.assertRaises(Denied): self.m.guard_cancel_stock_entry(self.se)


class AssetCustodyTests(Base):
    def setUp(self):
        super().setUp()
        self.m=load(INV+".custody_lifecycle","inventory_asset_custody/custody_lifecycle.py")
        self.row=Doc(asset="A",from_employee="EMP")
        self.move=Doc(name="M",company="C",purpose="Issue",assets=[self.row])
        self.f.db.get_value.return_value="CUST"
        self.custody=Doc(name="CUST",docstatus=1,asset="A",company="C",asset_movement="ISSUE",
                         custodian="EMP",custody_status="Active")
        self.f.get_doc.return_value=self.custody

    def test_no_unlinked_reassignment_during_custody(self):
        with self.assertRaises(Denied): self.m.guard_active_custody_movement(self.move)
        self.move.purpose="Receipt"
        with self.assertRaises(Denied): self.m.guard_active_custody_movement(self.move)

    def test_location_only_transfer_remains_available(self):
        self.move.purpose="Transfer"
        self.m.guard_active_custody_movement(self.move)

    def test_linked_return_but_not_reissue(self):
        self.move.purpose="Receipt"
        self.move.custom_asset_custody="CUST"
        self.move.custom_return_against_movement="ISSUE"
        self.m.guard_active_custody_movement(self.move)
        self.row.to_employee="OTHER"
        with self.assertRaises(Denied): self.m.guard_active_custody_movement(self.move)

    def test_return_cannot_be_cancelled_after_next_custody(self):
        self.move.purpose="Receipt"
        self.move.custom_asset_custody="CUST"
        self.move.custom_return_against_movement="ISSUE"
        self.custody.return_movement="M"
        self.custody.custody_status="Returned"
        with self.assertRaises(Denied): self.m.guard_cancel_movement(self.move)

    def test_printed_handover_value_matches_transaction_uom(self):
        service=load(INV+".handover_service","inventory_asset_custody/handover_service.py")
        self.assertEqual(service._unit_cost(Doc(basic_rate=2, conversion_factor=12)),24)


    def test_due_and_overdue_dates_include_zero_day_setting(self):
        from datetime import timedelta
        self.u.add_days=lambda date, days: self.u.getdate(date)+timedelta(days=days)
        self.u.get_url_to_form=Mock()
        service=load(INV+".scheduled_tasks","inventory_asset_custody/scheduled_tasks.py")
        self.assertEqual(service.due_status("2026-12-29","2026-12-29",0),"Return Due")
        self.assertEqual(service.due_status("2026-12-28","2026-12-29",0),"Overdue")
        self.assertEqual(service.due_status("2026-12-30","2026-12-29",0),"Active")
