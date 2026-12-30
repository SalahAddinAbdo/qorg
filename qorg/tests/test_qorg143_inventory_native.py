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


class IncidentActionTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load(INV+".actions", "inventory_asset_custody/actions.py")
        self.f.new_doc = Mock(side_effect=lambda dt: Doc(doctype=dt))
        self.row = Doc(item_code="ITEM", issued_qty=5, delivered_qty=4,
                       short_qty=1, damaged_qty=0, rejected_qty=0)
        self.source = Doc(name="H", docstatus=0, company="C", project="P",
                          discrepancy_status="Open", stock_entry="SE", items=[self.row])
        self.f.get_doc.return_value = self.source

    def test_saved_draft_with_discrepancy_can_seed_one_incident(self):
        incident = self.m.make_incident("Stock Handover", "H")
        self.assertEqual((incident.stock_handover, incident.item_code, incident.quantity),
                         ("H", "ITEM", 2))
        self.source.check_permission.assert_called_once_with("read")

    def test_closed_or_cancelled_handover_rejected(self):
        self.source.discrepancy_status = "None"
        with self.assertRaises(Denied):
            self.m.make_incident("Stock Handover", "H")
        self.source.discrepancy_status = "Open"
        self.source.docstatus = 2
        with self.assertRaises(Denied):
            self.m.make_incident("Stock Handover", "H")
        self.f.new_doc.assert_not_called()

    def test_multiple_differences_never_guess_item_or_quantity(self):
        self.source.get("items").append(Doc(item_code="OTHER", issued_qty=2,
                                     delivered_qty=2, short_qty=0, damaged_qty=1, rejected_qty=0))
        incident = self.m.make_incident("Stock Handover", "H")
        self.assertIsNone(incident.item_code)
        self.assertIsNone(incident.quantity)

    def test_custody_requires_submission_and_difference(self):
        self.f.get_doc.return_value = Doc(name="CUST",docstatus=0,company="C",
                                          difference_found=1,asset="A",custodian="E")
        with self.assertRaises(Denied):
            self.m.make_incident("Asset Custody","CUST")
        self.f.get_doc.return_value.docstatus=1
        self.assertEqual(self.m.make_incident("Asset Custody","CUST").asset,"A")
        self.f.get_doc.return_value.difference_found=0
        with self.assertRaises(Denied):
            self.m.make_incident("Asset Custody","CUST")

    def test_repair_requires_active_repair_decision_and_reuses_link(self):
        source=Doc(name="I",docstatus=2,asset="A",decision="Repair",company="C",incident_date="2026-12-29")
        self.f.get_doc.return_value=source
        with self.assertRaises(Denied):
            self.m.make_asset_repair("I")
        source.docstatus=0; source.decision="No Action"
        with self.assertRaises(Denied):
            self.m.make_asset_repair("I")
        source.decision="Repair"
        repair=self.m.make_asset_repair("I")
        self.assertEqual((repair.asset,repair.company,repair.failure_date),("A","C","2026-12-29"))
        source.asset_repair="R"
        existing=Doc(docstatus=0,asset="A",company="C")
        self.f.get_doc.side_effect=lambda dt,name: source if dt=="Asset Incident" else existing
        self.assertIs(self.m.make_asset_repair("I"),existing)
        existing.check_permission.assert_called_once_with("read")
        existing.custom_asset_incident="OTHER-INCIDENT"
        with self.assertRaises(Denied):
            self.m.make_asset_repair("I")
        existing.custom_asset_incident="I"
        existing.asset="OTHER"
        with self.assertRaises(Denied):
            self.m.make_asset_repair("I")

    def test_cancelled_incident_cannot_send_email(self):
        self.f.get_doc.return_value=Doc(docstatus=2,responsible_person="E")
        self.m._email=Mock()
        with self.assertRaises(Denied):
            self.m.send_incident_email("I")
        self.m._email.assert_not_called()

    def test_amended_incident_resets_cancelled_status_and_requires_decision(self):
        with patch.dict(sys.modules, {"frappe.model.document": mod("document", Document=object)}):
            controller=load("qorg.qorg.doctype.asset_incident.asset_incident","doctype/asset_incident/asset_incident.py")
        incident=controller.AssetIncident()
        incident.amended_from="OLD";incident.incident_status="Cancelled"
        incident.before_insert()
        self.assertEqual(incident.incident_status,"Draft")
        incident.decision=None
        with self.assertRaises(Denied):
            incident.before_submit()


class IncidentRepairLinkTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load(INV+".incident_repair", "inventory_asset_custody/incident_repair.py")
        self.incident = Doc(name="I", asset="A", company="C", decision="Repair",
                            docstatus=1, asset_repair=None)
        self.f.get_doc.return_value = self.incident
        self.m._lock_incident = Mock(return_value=self.incident)
        self.m._active_repair = Mock(return_value=None)
        self.repair = Doc(name="R", docstatus=0, asset="A", company="C",
                          custom_asset_incident="I", get_doc_before_save=Mock(return_value=None))

    def test_validation_and_link_uses_saved_document(self):
        self.m.validate_repair(self.repair)
        self.incident.check_permission.assert_called_once_with("read")
        self.m.link_repair(self.repair)
        self.f.db.set_value.assert_called_once_with("Asset Incident","I","asset_repair","R",update_modified=False)

    def test_duplicate_and_legacy_repair_are_blocked(self):
        self.m._active_repair.return_value="OTHER"
        with self.assertRaises(Denied): self.m.validate_repair(self.repair)
        self.m._active_repair.return_value=None
        self.incident.asset_repair="OLD"
        self.f.db.get_value.return_value=0
        with self.assertRaises(Denied): self.m.validate_repair(self.repair)
        self.f.db.get_value.return_value=2
        self.m.validate_repair(self.repair)

    def test_cancelled_or_mismatched_source_rejected(self):
        self.incident.docstatus=2
        with self.assertRaises(Denied): self.m.validate_repair(self.repair)
        self.incident.docstatus=1
        self.repair.company="OTHER"
        with self.assertRaises(Denied): self.m.validate_repair(self.repair)

    def test_unlink_or_reassign_saved_repair_is_blocked(self):
        self.repair.get_doc_before_save.return_value=Doc(custom_asset_incident="I")
        self.repair.custom_asset_incident=None
        with self.assertRaises(Denied): self.m.validate_repair(self.repair)

    def test_release_only_matching_link_and_not_replacement(self):
        self.incident.asset_repair="REPLACEMENT"
        self.m.release_repair(self.repair)
        self.f.db.set_value.assert_not_called()
        self.incident.asset_repair="R"
        self.m.release_repair(self.repair)
        self.f.db.set_value.assert_called_once_with("Asset Incident","I","asset_repair",None,update_modified=False)

    def test_incident_cancel_requires_unwinding_active_repair(self):
        self.m._active_repair.return_value="R"
        with self.assertRaises(Denied): self.m.guard_cancel_incident(self.incident)
        self.m._active_repair.return_value=None
        self.m.guard_cancel_incident(self.incident)

    def test_standard_repair_without_incident_untouched(self):
        self.repair.custom_asset_incident=None
        self.m.validate_repair(self.repair)
        self.m.link_repair(self.repair)
        self.m.release_repair(self.repair)
        self.m._lock_incident.assert_not_called()
        self.f.db.set_value.assert_not_called()
