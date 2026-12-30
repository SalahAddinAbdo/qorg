"""Source-level regression tests; the database and documents are explicit doubles."""
from unittest.mock import Mock, patch
import sys
from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod
from qorg.tests.test_qorg143_remediation import Record, load


class FrameworkTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load("qorg.qorg.procurement_contracting.contract_engine", "procurement_contracting/contract_engine.py")
        self.agreement = Doc(name="F1", docstatus=1, status="Active", company="C", currency="USD",
                             project=None, valid_from="2026-01-01", valid_to="2026-12-31", total_ceiling=100,
                             suppliers=[Record(name="FS1", supplier="S", active=1, ceiling_amount=60)])
        self.doc = Doc(name="CO1", framework_agreement="F1", company="C", currency="USD",
                       supplier="S", call_off_date="2026-01-05", amount=30)
        self.f.get_doc.return_value = self.agreement
        self.f.db.get_value.return_value = "F1"
        self.f.db.sql.return_value = [(20,)]

    def test_correct_order_passes(self):
        self.m.validate_framework_call_off(self.doc)
        self.assertIn("Validated", self.doc.validation_summary)
        self.assertIn("for update", self.f.db.sql.call_args.args[0])

    def test_currency_mismatch_rejected(self):
        self.doc.currency = "EUR"
        with self.assertRaises(Denied):
            self.m.validate_framework_call_off(self.doc)

    def test_ceiling_rejected(self):
        self.doc.amount = 90
        with self.assertRaises(Denied):
            self.m.validate_framework_call_off(self.doc)

    def test_supplier_ceiling_rejected(self):
        self.doc.amount = 50
        with self.assertRaises(Denied):
            self.m.validate_framework_call_off(self.doc)

    def test_zero_rejected(self):
        self.doc.amount = 0
        with self.assertRaises(Denied):
            self.m.validate_framework_call_off(self.doc)

    def test_call_off_rejects_unrelated_or_stopped_material_request(self):
        self.doc.material_request = "MR-1"
        self.doc.docstatus = 1
        request = Doc(company="Other", material_request_type="Purchase", docstatus=1, status="Pending")
        self.f.get_doc.side_effect = lambda dt, name: request if dt == "Material Request" else self.agreement
        with self.assertRaises(Denied):
            self.m.validate_framework_call_off(self.doc)
        request.company = "C"
        request.material_request_type = "Material Transfer"
        with self.assertRaises(Denied):
            self.m.validate_framework_call_off(self.doc)
        request.material_request_type = "Purchase"
        request.status = "Stopped"
        with self.assertRaises(Denied):
            self.m.validate_framework_call_off(self.doc)
        request.status = "Pending"
        request.docstatus = 0
        with self.assertRaises(Denied):
            self.m.validate_framework_call_off(self.doc)
        self.doc.docstatus = 0
        self.m.validate_framework_call_off(self.doc)
        request.docstatus = 1
        self.doc.docstatus = 1
        self.m.validate_framework_call_off(self.doc)

    def test_project_scoped_calloff_cannot_use_unrelated_material_request(self):
        self.doc.project = "P"
        self.doc.material_request = "MR-1"
        self.doc.docstatus = 1
        self.f.db.get_value.side_effect = lambda dt,*a,**kw: "C" if dt=="Project" else "F1"
        request = Doc(company="C", material_request_type="Purchase", docstatus=1,
                      status="Pending", items=[Record(project="Other")])
        self.f.get_doc.side_effect = lambda dt,name: request if dt=="Material Request" else self.agreement
        with self.assertRaisesRegex(Denied,"no items for the call-off Project"):
            self.m.validate_framework_call_off(self.doc)
        request.items = [Record(project="Other"),Record(project="P")]
        self.m.validate_framework_call_off(self.doc)
        self.f.db.get_value.side_effect = lambda dt,*a,**kw: "Other Company" if dt=="Project" else "F1"
        with self.assertRaisesRegex(Denied,"selected Company"):
            self.m.validate_framework_call_off(self.doc)

    def test_calloff_cancellation_preserves_active_linked_purchase_order(self):
        with patch.dict(sys.modules, {"frappe.model.document": mod("document", Document=Doc)}):
            controller=load("qorg.qorg.doctype.framework_call_off.framework_call_off",
                            "doctype/framework_call_off/framework_call_off.py")
        calloff=controller.FrameworkCallOff(framework_agreement="F1",purchase_order="PO-1")
        self.f.db.get_value.side_effect=lambda dt,*a,**kw: 1 if dt=="Purchase Order" else "F1"
        with self.assertRaisesRegex(Denied,"linked Purchase Order"):
            calloff.before_cancel()
        self.f.db.get_value.side_effect=lambda dt,*a,**kw: 2 if dt=="Purchase Order" else "F1"
        calloff.before_cancel()
        self.assertEqual(calloff.status,"Cancelled")

    def test_refresh_uses_actual_submitted_amount(self):
        self.m.refresh_framework_consumption(self.doc)
        self.f.db.set_value.assert_any_call("Framework Agreement", "F1", "consumed_amount", 20)
        self.f.db.set_value.assert_any_call("Framework Supplier", "FS1", "consumed_amount", 20, update_modified=False)


class FrameworkOrderTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load("qorg.qorg.procurement_contracting.framework_order",
                      "procurement_contracting/framework_order.py")
        self.co = Doc(name="CO",docstatus=1,status="Validated",purchase_order=None,
                      company="C",supplier="S",currency="USD",project="P",
                      material_request="MR",call_off_date="2026-01-05",amount=60)
        self.co.check_permission=Mock()
        self.agreement = Doc(name="FA",valid_to="2026-12-31")
        self.agreement.check_permission=Mock()
        self.m._locked_call_off=Mock(return_value=(self.co,self.agreement))
        self.m.validate_framework_call_off=Mock()
        self.order=Doc(name="PO",docstatus=0,custom_framework_call_off="CO",
                       company="C",supplier="S",currency="USD",transaction_date="2026-01-06",
                       grand_total=60,items=[Record(project="P",material_request="MR")])
        self.order.is_new=Mock(return_value=True)
        self.order.precision=Mock(return_value=2)
        self.m.flt=lambda x,precision=None: round(float(x or 0),precision) if precision is not None else float(x or 0)

    def test_valid_order_and_amount_guard(self):
        self.m.validate_order(self.order)
        self.order.grand_total=61
        with self.assertRaises(Denied):
            self.m.validate_order(self.order)

    def test_wrong_supplier_project_request_and_existing_order(self):
        self.order.supplier="Other"
        with self.assertRaises(Denied):
            self.m.validate_order(self.order)
        self.order.supplier="S"
        self.order["items"][0]["project"]="Other"
        with self.assertRaises(Denied):
            self.m.validate_order(self.order)
        self.order["items"][0]["project"]="P"
        self.order["items"][0]["material_request"]="Other"
        with self.assertRaises(Denied):
            self.m.validate_order(self.order)
        self.order["items"][0]["material_request"]="MR"
        self.co.purchase_order="Other"
        with self.assertRaises(Denied):
            self.m.validate_order(self.order)

    def test_link_and_release_only_matching_order(self):
        self.m.link_order(self.order)
        self.f.db.set_value.assert_called_with("Framework Call Off","CO",
            {"purchase_order":"PO","status":"Purchase Order Created"})
        self.co.purchase_order="Other"
        self.f.db.set_value.reset_mock()
        self.m.release_order(self.order)
        self.f.db.set_value.assert_not_called()
        self.co.purchase_order="PO"
        self.m.release_order(self.order)
        self.f.db.set_value.assert_called_with("Framework Call Off","CO",
            {"purchase_order":None,"status":"Validated"})


class TrainingTests(Base):
    def setUp(self):
        super().setUp()
        self.u.add_days = lambda d, n: d
        self.m = load("qorg.qorg.employee_lifecycle.training", "employee_lifecycle/training.py")

    def test_localized_missing_still_incomplete(self):
        self.m._ = lambda text: "عنصر مطلوب {0}" if "{0}" in text else "غير مكتمل"
        rule = dict(component="Practical", weight=100, required=1, must_pass=1, pass_score=70)
        self.assertEqual(self.m.calculate_training_result(100, [rule], {}, 60)["result"], "Incomplete")

    def test_failed_not_incomplete(self):
        rule = dict(component="Practical", weight=100, required=1, must_pass=1, pass_score=70)
        out = self.m.calculate_training_result(100, [rule], {"Practical": Record(percentage=50)}, 40)
        self.assertEqual(out["result"], "Failed")

    def test_zero_pass_score_is_not_reset(self):
        self.assertEqual(self.m._default(Record(qorg_training_pass_score=0), "qorg_training_pass_score", 60), 0)

    def test_new_submitted_assessment_rejected(self):
        doc = Doc(status="Submitted", get_doc_before_save=lambda: None)
        with self.assertRaises(Denied):
            self.m.validate_assessment(doc)

    def test_submitted_native_result_not_mutated(self):
        self.f.db.get_value.return_value = "RESULT"
        with self.assertRaises(Denied):
            self.m.sync_training_result("EVENT")
        self.f.get_doc.assert_not_called()


class CommitmentTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load("qorg.qorg.procurement_contracting.commitment_engine", "procurement_contracting/commitment_engine.py")
        self.ledger = Doc(name="CL", entries=[Record(stage="Accepted", reference_doctype="Procure Acceptance",
                 reference_name="A1", amount=30, direction="Increase")])
        self.ledger.append = lambda field, value: self.ledger[field].append(Record(value))
        self.ledger.save = Mock()
        self.f.get_doc.return_value = self.ledger
        self.f.db.get_value.return_value = "CL"

    def test_reverse_original_amount_and_idempotency(self):
        for _ in range(2):
            self.m.record("P", "Accepted", "Procure Acceptance", "A1", 99, "Decrease")
        self.assertEqual(len(self.ledger.entries), 2)
        self.assertEqual(self.ledger.entries[-1].amount, 30)
        self.assertEqual(self.ledger.accepted, 0)
        self.ledger.save.assert_called_once()

    def test_reverse_without_original_event_noop(self):
        self.m.record("P", "Accepted", "Procure Acceptance", "A2", 99, "Decrease")
        self.ledger.save.assert_not_called()


class AcceptanceTests(Base):
    def setUp(self):
        super().setUp()
        gate_name = "qorg.qorg.enterprise_foundation.feature_gates"
        sys.modules[gate_name] = mod(gate_name, procurement_gate_enabled=lambda *a: True)
        self.m = load("qorg.qorg.procurement_contracting.acceptance", "procurement_contracting/acceptance.py")
        self.order = Doc(name="PO", company="C", currency="USD", docstatus=1, net_total=100)
        self.f.get_single = Mock(return_value=Record(qorg_require_acceptance_before_service_invoice=1))
        self.f.db.get_value.return_value = "Services"
        self.doc = Doc(name="PI", currency="USD", is_return=0, items=[Record(purchase_order="PO", net_amount=40)])

    def test_invoice_cumulative_cap(self):
        with patch.object(self.m, "lock_order", return_value=self.order), patch.object(self.m, "process_for_order", return_value="P"), patch.object(self.m, "accepted_total", return_value=70), patch.object(self.m, "invoiced_total", return_value=40):
            with self.assertRaises(Denied):
                self.m.validate_purchase_invoice(self.doc)
            self.doc["items"][0].net_amount = 30
            self.m.validate_purchase_invoice(self.doc)

    def test_return_not_blocked_by_receipt_control(self):
        self.doc.is_return = 1
        with patch.object(self.m, "lock_order") as lock:
            self.m.validate_purchase_invoice(self.doc)
            lock.assert_not_called()

    def test_cancel_acceptance_preserves_coverage(self):
        doc = Doc(name="A", accepted=1, purchase_order="PO", procurement_process="P")
        with patch.object(self.m, "lock_order", return_value=self.order), patch.object(self.m, "accepted_total", return_value=20), patch.object(self.m, "invoiced_total", return_value=30):
            with self.assertRaises(Denied):
                self.m.before_cancel_acceptance(doc)


class RecruitmentTests(Base):
    def test_next_candidate_skips_terminal_and_unranked(self):
        from qorg.qorg.recruitment_extensions import constants
        self.m = load("qorg.qorg.recruitment_extensions.services", "recruitment_extensions/services.py")
        self.f.get_all.return_value = [
            Record(name="expired", qorg_selection_priority=1, qorg_selection_status="Expired"),
            Record(name="appointed", qorg_selection_priority=2, qorg_selection_status="Appointment Issued"),
            Record(name="unranked", qorg_selection_priority=0, qorg_selection_status=None),
            Record(name="next", qorg_selection_priority=3, qorg_selection_status=None),
        ]
        self.assertEqual(self.m.next_offer_candidate("OPENING"), "next")
