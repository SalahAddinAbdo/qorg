"""Document lifecycle presentation and time-reservation regression contracts."""
from unittest.mock import Mock
from qorg.tests.test_qorg143_remediation import Record, load
from qorg.tests.test_qorg143_security_remediation import Base


class OperationalStatusTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load("qorg.qorg.document_cycles.status", "document_cycles/status.py")
        self.fnd = load("qorg.qorg.document_cycles.findings", "document_cycles/findings.py")

    def test_unpaid_and_intermediate_closure_are_not_complete(self):
        for status in ("Unpaid", "Submission Closed", "Opening Completed", "Award Approved"):
            self.assertEqual(self.m.normalize_status(Record(docstatus=1, status=status, workflow_state="Approved")), "In Progress")
        self.assertTrue(self.m.is_overdue(Record(docstatus=1, status="Unpaid", due_date="2026-06-01")))
        self.assertEqual(self.m.normalize_status(Record(docstatus=1, status="Partly Paid")), "Partially Completed")

    def test_native_docstatus_and_optional_approval(self):
        self.assertEqual(self.m.normalize_status(Record(docstatus=2, status="Paid")), "Cancelled")
        self.assertEqual(self.m.normalize_status(Record(docstatus=0, status="Approved")), "Pending")
        row = Record(docstatus=0, status="Draft", workflow_state="Rejected")
        self.assertEqual(self.m.normalize_status(row), "Draft")
        self.assertEqual(self.m.normalize_status(row, active_workflow_state="Rejected"), "Rejected")

    def test_non_submittable_operational_state_and_intermediate_approval(self):
        self.assertEqual(self.m.normalize_status(Record(docstatus=0, status="Completed"), submittable=False), "Completed")
        self.assertEqual(self.m.normalize_status(Record(docstatus=0, status="Cancelled"), submittable=False), "Cancelled")
        self.assertEqual(self.m.normalize_status(Record(docstatus=0, status="Approved", doctype="Project Workplan Activity"), submittable=False), "In Progress")
        self.assertEqual(self.m.normalize_status(Record(docstatus=1, status="Approved", doctype="Project Change Request")), "In Progress")

    def test_cancelled_or_draft_document_does_not_count_as_fulfilment(self):
        nodes = [
            Record(id="PO", doctype="Purchase Order", docstatus=1, normalized_status="In Progress"),
            Record(id="PR", doctype="Purchase Receipt", docstatus=2, normalized_status="Cancelled"),
        ]
        graph = dict(nodes=nodes, edges=[dict(source="PO", target="PR")])
        self.assertIn("ORDER_WITHOUT_FULFILMENT", [r["code"] for r in self.fnd.procurement_findings(graph)])
        nodes[1]["docstatus"] = 0
        self.assertIn("ORDER_WITHOUT_FULFILMENT", [r["code"] for r in self.fnd.procurement_findings(graph)])
        nodes[1]["docstatus"] = 1
        self.assertNotIn("ORDER_WITHOUT_FULFILMENT", [r["code"] for r in self.fnd.procurement_findings(graph)])


class TimeReservationScopeTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load("qorg.qorg.employee_mobility.time_scope", "employee_mobility/time_scope.py")
        self.f.get_meta.return_value = Record(has_field=lambda f: f in ("workflow_state", "custom_approval"))
        self.f.db.has_column.return_value = True

    def test_inactive_workflow_does_not_use_stored_state(self):
        self.f.db.get_value.return_value = None
        self.assertEqual(self.m.non_rejected_draft_condition(), "1=1")

    def test_active_workflow_excludes_only_rejected_drafts(self):
        self.f.db.get_value.return_value = "workflow_state"
        self.assertEqual(self.m.non_rejected_draft_condition("p"),
                         "(p.docstatus != 0 or coalesce(p.`workflow_state`,'') != 'Rejected')")
        self.f.db.get_value.return_value = "custom_approval"
        self.assertIn("`custom_approval`", self.m.non_rejected_draft_condition())

    def test_unknown_field_and_invalid_sql_identifier_fail_safe(self):
        for field in ("does_not_exist", "workflow_state` or 1=1 --"):
            self.f.db.get_value.return_value = field
            self.assertEqual(self.m.non_rejected_draft_condition(), "1=1")
        self.f.db.get_value.return_value = "workflow_state"
        self.f.db.has_column.return_value = False
        self.assertEqual(self.m.non_rejected_draft_condition(), "1=1")
