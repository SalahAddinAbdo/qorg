"""Source-level regressions for native state transitions; no Frappe site required."""
import unittest
import sys
from datetime import date, timedelta
from unittest.mock import Mock, patch
from types import SimpleNamespace

from qorg.tests.test_qorg143_remediation import fake_frappe, load, Record
from qorg.tests.test_qorg143_closeout_remediation import module

PM = "qorg.qorg.project_management."
RECRUITMENT = "qorg.qorg.recruitment_extensions."


class NativeLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.frappe, utils = fake_frappe()
        utils.add_days = lambda day, n: day + timedelta(days=n)
        utils.now_datetime = lambda: "2026-12-27 00:00:00"
        self.frappe._ = lambda x: x
        self.frappe.PermissionError = PermissionError
        self.frappe.throw = Mock(side_effect=ValueError)
        self.frappe.whitelist = lambda **kw: lambda f: f
        self.frappe.get_roles = Mock(return_value=["HR User"])
        self.frappe.session = SimpleNamespace(user="test@example.org")
        self.patcher = patch.dict(sys.modules, {
            "frappe": self.frappe, "frappe.utils": utils,
            PM+"settings": module(PM+"settings", get_project_cycle_settings=Mock()),
            RECRUITMENT+"settings": module(RECRUITMENT+"settings", get_settings=Mock()),
        })
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_pending_change_alert_uses_submitted_approval(self):
        engine = load(PM+"notification_engine", "project_management/notification_engine.py")
        doc = Record(docstatus=1, status="Approved", change_applied=0, target_implementation_date="2026-06-10")
        doc.meta = SimpleNamespace(has_field=lambda f: f in doc)
        rule = Record(notification_key="change_pending_implementation", due_soon_days=0)
        self.assertTrue(engine._matches(rule, doc, date(2026, 6, 15)))
        for status, applied, native in [("Implemented",1,1),("Approved",1,1),("Approved",0,0),("Approved",0,2)]:
            doc.update(status=status,change_applied=applied,docstatus=native)
            self.assertFalse(engine._matches(rule, doc, date(2026, 6, 15)))

    def test_progress_alert_ignores_workflow_state(self):
        engine = load(PM+"notification_engine", "project_management/notification_engine.py")
        doc = Record(status="Draft", workflow_state="Approved", period_end_date="2026-06-10", docstatus=0)
        doc.meta = SimpleNamespace(has_field=lambda f: f in doc)
        rule = Record(notification_key="progress_update_overdue", due_soon_days=0)
        self.assertTrue(engine._matches(rule, doc, date(2026, 6, 15)))
        doc["status"] = "Approved"
        self.assertFalse(engine._matches(rule, doc, date(2026, 6, 15)))

    def test_approved_closure_alert_tracks_active_action_deadlines(self):
        engine = load(PM+"notification_engine", "project_management/notification_engine.py")
        rule=Record(notification_key="closure_action_overdue",due_soon_days=7)
        action=Record(status="Open",due_date="2026-06-10")
        doc=Record(status="Approved",docstatus=1,outstanding_actions=[action],follow_up_end_date="2026-07-01")
        doc.meta=SimpleNamespace(has_field=lambda f:f in doc)
        self.assertTrue(engine._matches(rule,doc,date(2026,6,15)))
        action["status"]="Completed"
        self.assertFalse(engine._matches(rule,doc,date(2026,6,15)))
        action["status"]="In Progress"; action["due_date"]="2026-06-15"
        self.assertFalse(engine._matches(rule,doc,date(2026,6,15)))
        action["due_date"]=None
        self.assertFalse(engine._matches(rule,doc,date(2026,6,15)))
        doc["follow_up_end_date"]="2026-06-10"
        self.assertTrue(engine._matches(rule,doc,date(2026,6,15)))
        doc["docstatus"]=2
        self.assertFalse(engine._matches(rule,doc,date(2026,6,15)))

    def test_inactive_risk_does_not_generate_overdue_review(self):
        engine=load(PM+"notification_engine","project_management/notification_engine.py")
        doc=Record(status="Inactive",docstatus=0,next_review_date="2026-06-10")
        doc.meta=SimpleNamespace(has_field=lambda f:f in doc)
        rule=Record(notification_key="risk_review_overdue",due_soon_days=0)
        self.assertFalse(engine._matches(rule,doc,date(2026,6,15)))

    def test_recruitment_strict_mapping_and_send_role(self):
        service = load(RECRUITMENT+"notifications", "recruitment_extensions/notifications.py")
        template = "Recruitment - Reserve Candidate - Bilingual"
        self.assertEqual(service._validate_mapping("Reserve Notice","Job Applicant",template), "Reserve Candidate")
        with self.assertRaises(ValueError):
            service._validate_mapping("Unknown","Salary Slip",template)
        with self.assertRaises(ValueError):
            service._validate_mapping("Reserve Candidate","Job Applicant","Unrelated template")
        service._require_role()
        with self.assertRaises(ValueError):
            service._require_role(send=True)
        self.frappe.get_roles.return_value = ["Recruitment Manager"]
        service._require_role(send=True)

    def test_typed_change_values(self):
        service = load(PM+"services.change_control","project_management/services/change_control.py")
        df = Record(fieldtype="Float")
        self.assertTrue(service._matches(df, 1.0, "1"))
        self.assertFalse(service._matches(df, 2, "1"))
        with self.assertRaises(ValueError):
            service._typed_value(df,"nan")
        with self.assertRaises(ValueError):
            service._typed_value(Record(fieldtype="Int"),"1.5")
