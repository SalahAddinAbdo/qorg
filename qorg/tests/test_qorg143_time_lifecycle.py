"""Operational closure tests with mocked Frappe APIs; not site tests."""
from unittest.mock import Mock
from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied
from qorg.tests.test_qorg143_remediation import load

M = "qorg.qorg.employee_mobility"


class ClosureTests(Base):
    def setUp(self):
        super().setUp()
        self.state = load(M + ".time_state", "employee_mobility/time_state.py")
        self.doc = Doc(docstatus=1, reconciliation_status="Matched", processing_status="Not Required",
                       timing="Late Arrival", permission_status="Ready to Close", workflow_state="Approved")
        self.f.db.get_value.return_value = None

    def test_independent_status_and_legacy_closure(self):
        self.assertEqual(self.state.status_for(self.doc), "Ready to Close")
        self.doc.workflow_state = "Closed"
        self.assertFalse(self.state.is_closed(self.doc))
        self.doc.permission_status = None
        self.assertTrue(self.state.is_closed(self.doc))
        self.doc.docstatus = 2
        self.assertEqual(self.state.status_for(self.doc), "Cancelled")

    def test_native_processing_must_be_submitted(self):
        self.doc.processing_status = "Completed"
        self.doc.treatment = "Convert to Leave"
        self.doc.leave_application = "LEAVE"
        with self.assertRaises(Denied):
            self.state.validate_close(self.doc)
        self.f.db.get_value.return_value = 1
        self.state.validate_close(self.doc)

    def test_full_shift_requires_submitted_attendance(self):
        self.doc.timing = "Full Shift"
        self.doc.attendance_request = "AR"
        with self.assertRaises(Denied):
            self.state.validate_close(self.doc)
        self.f.db.get_value.return_value = 1
        self.state.validate_close(self.doc)

    def test_pending_processing_cannot_close(self):
        self.doc.processing_status = "Pending"
        with self.assertRaises(Denied):
            self.state.validate_close(self.doc)

    def test_custom_workflow_not_overwritten(self):
        self.f.db.get_value.return_value = {"name": "Custom Workflow", "workflow_state_field": "custom_approval"}
        self.assertEqual(self.state.managed_state_values("Action Pending"), {})
        self.assertTrue(self.state.workflow_owns_closure(self.doc))
        self.doc.custom_approval = "Closed"
        self.assertTrue(self.state.workflow_closing(self.doc, Doc(custom_approval="Approved")))
        self.assertFalse(self.state.workflow_owns_closure(self.doc))

    def test_managed_workflow_only_when_active_and_state_exists(self):
        self.assertEqual(self.state.managed_state_values("Action Pending"), {})
        self.f.db.get_value.return_value = {"name":"Time Permission", "workflow_state_field":"workflow_state"}
        self.assertEqual(self.state.managed_state_values("Action Pending"), {"workflow_state":"Action Pending"})
        self.f.db.exists.return_value = False
        self.assertEqual(self.state.managed_state_values("Action Pending"), {})

    def test_backfill_keeps_legacy_closed_and_does_not_modify_timestamp(self):
        self.f.db.has_column = Mock(return_value=True)
        self.doc.name = "TP"
        self.doc.permission_status = None
        self.doc.workflow_state = "Closed"
        self.f.get_all.return_value = [self.doc]
        patch = load("qorg.qorg.patches.v6_16.backfill_time_permission_status",
                     "patches/v6_16/backfill_time_permission_status.py")
        patch.execute()
        self.f.db.set_value.assert_called_once_with("Employee Time Permission", "TP", "permission_status",
                                                    "Closed", update_modified=False)
        self.assertEqual(self.f.get_all.call_args.kwargs["filters"], {"permission_status":["is","not set"]})
