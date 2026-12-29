"""Regression tests for notification provisioning and default trigger repair."""
from unittest.mock import Mock
from qorg.tests.test_qorg143_security_remediation import Base
from qorg.tests.test_qorg143_remediation import load, Record

M = "qorg.qorg.employee_mobility"


class NotificationTriggerTests(Base):
    def setUp(self):
        super().setUp()
        self.helper = load(M + ".notify_setup", "employee_mobility/notify_setup.py")
        self.config = load(M + ".notifications", "employee_mobility/notifications.py")
        self.f.clear_document_cache = Mock()
        self.f.client_cache = Mock()
        self.helper._validate_spec = Mock()
        self.spec = next(s for s in self.config.NOTIFICATIONS if s["name"] == "Time Action")
        self.old = self.config.LEGACY_TRIGGERS["Time Action"]
        self.row = Record(module="QOrg", is_standard=0, document_type="Employee Time Permission",
                          condition_type="Python", **self.old)
        self.f.db.get_value.return_value = self.row

    def test_default_operational_trigger_only(self):
        self.assertEqual(self.helper.repair_default_trigger(self.spec,self.old),"updated")
        self.f.db.set_value.assert_called_once_with("Notification","Time Action",{
            "event":"Value Change","value_changed":"permission_status",
            "condition":"doc.docstatus == 1 and doc.permission_status == 'Action Pending'"})
        self.f.clear_document_cache.assert_called_once_with("Notification","Time Action")
        self.f.client_cache.delete_keys.assert_called_once_with("notifications::")

    def test_custom_condition_preserved(self):
        self.row["condition"] = "doc.company == 'Example'"
        self.assertEqual(self.helper.repair_default_trigger(self.spec,self.old),"customized")
        self.f.db.set_value.assert_not_called()

    def test_foreign_standard_notification_preserved(self):
        self.row["module"] = "Custom"
        self.assertEqual(self.helper.repair_default_trigger(self.spec,self.old),"customized")
        self.f.db.set_value.assert_not_called()

    def test_idempotent_after_upgrade(self):
        self.row.update({key:self.spec[key] for key in ("event","condition","value_changed")})
        self.assertEqual(self.helper.repair_default_trigger(self.spec,self.old),"unchanged")
        self.f.db.set_value.assert_not_called()

    def test_report_due_uses_draft_only_and_travel_ready_uses_submission(self):
        specs = {s["name"]:s for s in self.config.NOTIFICATIONS}
        self.assertEqual(specs["Report Due"]["condition"],"doc.docstatus == 0")
        self.assertEqual(specs["Report Due"]["event"],"Days Before")
        self.assertEqual(specs["Travel Ready"]["event"],"Submit")
