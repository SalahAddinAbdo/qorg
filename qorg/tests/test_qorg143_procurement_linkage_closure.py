"""Procurement lifecycle regression tests using the explicit Frappe test doubles."""
import sys
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_remediation import Record, load
from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod

PACKAGE = "qorg.qorg.procurement_contracting."


class TestProcurementLinkageClosure(Base):
    def setUp(self):
        super().setUp()
        sys.modules[PACKAGE + "settings"] = mod(PACKAGE + "settings", get_setting=lambda *a: 1)
        self.mr = load(PACKAGE + "material_request", "procurement_contracting/material_request.py")
        self.actions = load(PACKAGE + "actions", "procurement_contracting/actions.py")
        self.request = Doc(name="MR1", docstatus=1, material_request_type="Purchase", status="Submitted",
                           company="C", custom_project="P1", custom_procurement_method="METHOD-1",
                           custom_procurement_next_action="Create Procurement Process",
                           custom_estimated_procurement_value=500, custom_procurement_type="Services",
                           custom_procurement_policy_rule="RULE-1", title="Test request",
                           items=[Record(qty=1)])
        self.method = Record(docstatus=1, disabled=0, requires_procurement_process=1,
                             default_technical_weight=70, default_financial_weight=30,
                             default_technical_threshold=70, requires_two_envelope=1)
        self.created = Doc(name="PROCESS-1")
        self.created.insert = Mock()
        self.f.get_cached_value = Mock(return_value="USD")
        self.f.db.get_value.return_value = None
        self.f.get_doc.side_effect = self.get_doc

    def get_doc(self, dt, name=None):
        if isinstance(dt, dict):
            self.values = dt
            return self.created
        if dt == "Material Request":
            return self.request
        if dt == "Procurement Method":
            return self.method
        raise AssertionError((dt, name))

    def test_native_request_header_custom_project_is_mapped(self):
        self.assertEqual(self.actions.create_or_open_procurement_process("MR1"), "PROCESS-1")
        self.assertEqual(self.values["project"], "P1")
        self.assertEqual(self.values["procurement_type"], "Services")
        self.created.insert.assert_called_once()

    def test_mixed_project_request_does_not_inherit_single_project(self):
        self.request.custom_project = None
        self.request["items"] = [Record(project="P1"), Record(project="P2")]
        self.actions.create_or_open_procurement_process("MR1")
        self.assertIsNone(self.values["project"])

    def test_projectless_request_does_not_crash_on_missing_native_field(self):
        self.request.custom_project = None
        self.assertNotIn("project", self.request)
        self.actions.create_or_open_procurement_process("MR1")
        self.assertIsNone(self.values["project"])

    def test_stopped_request_cannot_start_process_or_standard_buying(self):
        self.request.status = "Stopped"
        for action in (lambda: self.actions.create_or_open_procurement_process("MR1"),
                       lambda: self.actions.validate_standard_buying_action("MR1", "Create RFQ"),
                       lambda: self.actions.validate_standard_buying_action("MR1", "Create Purchase Order")):
            with self.assertRaises(Denied):
                action()
        self.created.insert.assert_not_called()

    def test_disabled_method_blocks_new_process(self):
        self.method["disabled"] = 1
        with self.assertRaises(Denied):
            self.actions.create_or_open_procurement_process("MR1")

    def test_direct_method_cannot_create_managed_process_even_with_stale_next_action(self):
        self.method["requires_procurement_process"] = 0
        with self.assertRaises(Denied):
            self.actions.create_or_open_procurement_process("MR1")
        self.created.insert.assert_not_called()

    def test_contract_type_uses_procurement_type_not_named_series(self):
        for procurement_type, contract_type in {
            "Goods": "Goods Supply Contract", "Services": "Service Contract",
            "Works": "Works Contract", "Consultancy": "Consultancy Contract", "Mixed": None,
        }.items():
            with self.subTest(procurement_type=procurement_type):
                self.assertEqual(self.actions._unified_contract_type(
                    Record(procurement_type=procurement_type, procurement_method="PRO-2026-00001")),
                    contract_type)

    def test_cancelled_process_blocks_all_stage_actions(self):
        for doctype, spec in self.actions.PROCESS_STAGES.items():
            process = Doc(name="P1", docstatus=2, status=spec["states"][-1])
            self.f.get_doc.side_effect = lambda *a: process
            with self.subTest(doctype=doctype), self.assertRaises(Denied):
                self.actions.create_or_open_process_stage("P1", doctype)

    def test_cancelled_process_blocks_direct_contract_action(self):
        award = Doc(name="A1", docstatus=1, decision="Approved", procurement_process="P1",
                    awarded_supplier="S1", awarded_amount=500)
        process = Doc(name="P1", docstatus=2, status="Closed", procurement_type="Services")
        self.f.get_doc.side_effect = lambda dt, *a: award if dt == "Award Decision" else process
        with self.assertRaises(Denied):
            self.actions.create_or_open_contract("A1")

    def test_framework_row_project_uses_header_fallback_and_explicit_row(self):
        self.assertEqual(self.mr.material_request_row_project(self.request, Record()), "P1")
        self.assertEqual(self.mr.material_request_row_project(self.request, Record(project="P2")), "P2")
        self.assertIsNone(self.mr.material_request_row_project(self.request, Record(project="P2", custom_project="P3")))
        self.request["project"] = "P4"
        self.assertIsNone(self.mr.material_request_row_project(self.request, Record()))

    def test_setup_approval_refuses_direct_method_and_mismatched_request(self):
        stages = load(PACKAGE + "stage_controls", "procurement_contracting/stage_controls.py")
        doc = Doc(name="P1", status="Setup Approved", procurement_method="METHOD-1",
                  material_request="MR1", company="C", project="P1")
        doc.get_doc_before_save = Mock(return_value=Record(status="Draft Setup"))
        self.method["requires_procurement_process"] = 0
        with self.assertRaises(Denied):
            stages.validate_process_progress(doc)
        self.method["requires_procurement_process"] = 1
        doc.project = "OTHER"
        with self.assertRaises(Denied):
            stages.validate_process_progress(doc)
        doc.project = "P1"
        engine = mod(PACKAGE + "process_engine", validate_approval_setup=Mock())
        with patch.dict(sys.modules, {PACKAGE + "process_engine": engine}):
            stages.validate_process_progress(doc)
        engine.validate_approval_setup.assert_called_once_with(doc, self.method)

    def test_exception_approval_is_invalidated_by_project_currency_and_policy_changes(self):
        route = load("qorg.qorg.finance_period_control.procurement_route",
                     "finance_period_control/procurement_route.py")
        fields = ("custom_project", "custom_budget_line", "custom_procurement_policy_rule",
                  "custom_procurement_type", "custom_procurement_risk_level")
        self.request.update(qorg_route_approval_status="Approved", qorg_route_approved_by="manager",
                            qorg_route_approved_on="2026-12-30")
        for field in fields:
            old = Record(self.request)
            self.request.get_doc_before_save = Mock(return_value=old)
            self.request[field] = "CHANGED"
            with self.subTest(field=field):
                route._preserve_local_approval(self.request)
                self.assertEqual(self.request.qorg_route_approval_status, "Pending")
            self.request.update(old)
        self.request["items"] = [Record(item_code="I", qty=1, custom_estimate_currency="USD")]
        old = Record(self.request)
        old["items"] = [Record(self.request["items"][0])]
        self.request.get_doc_before_save = Mock(return_value=old)
        self.request["items"][0]["custom_estimate_currency"] = "EUR"
        route._preserve_local_approval(self.request)
        self.assertEqual(self.request.qorg_route_approval_status, "Pending")

    def test_framework_call_off_rejects_other_header_project(self):
        engine = load(PACKAGE + "contract_engine", "procurement_contracting/contract_engine.py")
        agreement = Record(name="FA1", docstatus=1, status="Active", company="C", currency="USD",
                           project=None, valid_from="2026-01-01", valid_to="2026-12-31",
                           total_ceiling=1000, suppliers=[Record(supplier="S1", active=1, ceiling_amount=1000)])
        engine.lock_framework = Mock(return_value=agreement)
        engine.framework_consumption = Mock(return_value=0)
        self.request["items"] = [Record(item_code="I1")]
        self.f.db.get_value.return_value = "C"
        call_off = Doc(name="FCO1", framework_agreement="FA1", company="C", currency="USD",
                       project="P1", supplier="S1", amount=100, call_off_date="2026-12-30",
                       material_request="MR1", docstatus=1)
        engine.validate_framework_call_off(call_off)
        call_off.project = "OTHER"
        with self.assertRaises(Denied):
            engine.validate_framework_call_off(call_off)

    def test_framework_mapping_uses_only_requested_project_rows(self):
        from types import SimpleNamespace

        class NativeDoc(SimpleNamespace):
            def get(self, field, default=None):
                return getattr(self, field, default)
            def set(self, field, value):
                setattr(self, field, value)
            def update(self, values):
                self.__dict__.update(values)

        engine = load(PACKAGE + "framework_order", "procurement_contracting/framework_order.py")
        call_off = Doc(name="FCO1", docstatus=1, status="Validated", purchase_order=None,
                       project="P1", material_request="MR1", company="C", supplier="S1", currency="USD")
        agreement = Doc(name="FA1", procurement_process="PROCESS-1")
        engine._locked_call_off = Mock(return_value=(call_off, agreement))
        engine.validate_framework_call_off = Mock()
        self.request["items"] = [Record(name="R1"), Record(name="R2", project="OTHER")]
        order = NativeDoc(items=[Record(material_request_item="R1"),
                                 Record(material_request_item="R2", project="OTHER")])
        module = "erpnext.stock.doctype.material_request.material_request"
        with patch.dict(sys.modules, {module: mod(module, make_purchase_order=Mock(return_value=order))}):
            result = engine.make_purchase_order("FCO1")
        self.assertEqual([row.material_request_item for row in result.items], ["R1"])
        self.assertEqual(result.project, "P1")

    def test_process_submit_requires_closed_status_and_approved_award(self):
        engine = mod(PACKAGE + "process_engine", validate_process_setup=Mock(), freeze_setup=Mock(),
                     assert_not_frozen=Mock(), copy_template=Mock(), freeze_approved_setup=Mock())
        stages = mod(PACKAGE + "stage_controls", approved_award=Mock())
        with patch.dict(sys.modules, {PACKAGE + "process_engine": engine, PACKAGE + "stage_controls": stages,
                                      "frappe.model.document": mod("frappe.model.document", Document=object)}):
            process_module = load("qorg.qorg.doctype.procurement_process.procurement_process",
                                  "doctype/procurement_process/procurement_process.py")
            doc = process_module.ProcurementProcess()
            doc.name = "P1"
            doc.status = "Draft Setup"
            doc.setup_frozen = 0
            with self.assertRaises(Denied):
                doc.before_submit()
            stages.approved_award.assert_not_called()
            doc.status = "Closed"
            doc.before_submit()
            stages.approved_award.assert_called_once_with("P1")
            engine.freeze_setup.assert_called_once_with(doc)
