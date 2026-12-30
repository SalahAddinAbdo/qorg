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

    def test_vehicle_assignment_trigger_is_submit_and_legacy_upgrade_is_safe(self):
        fleet = load(M + ".fleet_notify", "employee_mobility/fleet_notify.py")
        spec = next(s for s in fleet.NOTICES if s["name"] == "Vehicle Assignment")
        old = fleet.LEGACY_TRIGGERS["Vehicle Assignment"]
        row = Record(module="QOrg", is_standard=0, document_type="Vehicle Request", condition_type="Python", **old)
        self.f.db.get_value.return_value = row
        self.assertEqual(self.helper.repair_default_trigger(spec, old), "updated")
        self.f.db.set_value.assert_called_once_with("Notification", "Vehicle Assignment", {
            "event":"Submit", "value_changed":"", "condition":"doc.docstatus == 1 and doc.vehicle and doc.driver"})
        self.f.db.set_value.reset_mock()
        row["condition"] = "custom condition"
        self.assertEqual(self.helper.repair_default_trigger(spec, old), "customized")
        self.f.db.set_value.assert_not_called()

    def test_report_due_uses_draft_only_and_travel_ready_uses_submission(self):
        specs = {s["name"]:s for s in self.config.NOTIFICATIONS}
        self.assertEqual(specs["Report Due"]["condition"],"doc.docstatus == 0")
        self.assertEqual(specs["Report Due"]["event"],"Days Before")
        self.assertEqual(specs["Travel Ready"]["event"],"Submit")


class DispatchTests(Base):
    def setUp(self):
        super().setUp()
        from datetime import date, timedelta
        self.u.add_days = lambda d,days: d+timedelta(days=days)
        self.u.getdate = lambda d: d if isinstance(d,date) else date.fromisoformat(str(d)[:10])
        self.u.nowdate = lambda: "2026-12-29"
        self.u.cint = lambda v: int(v or 0)
        self.m = load(M+".notification_dispatch","employee_mobility/notification_dispatch.py")
        self.f.enqueue = Mock()
        self.f.log_error = Mock()

    def test_settlement_queues_only_on_new_actionable_state_after_commit(self):
        from qorg.tests.test_qorg143_security_remediation import Doc
        doc = Doc(name="T")
        for old,new in (("Settled","Settled"),("Employee Payable","Employee Payable"),("Employee Payable","Settled")):
            self.m.queue_settlement_notice(doc,old,new)
        self.f.db.after_commit.add.assert_not_called()
        self.m.queue_settlement_notice(doc,"Advance Paid","Employee Payable")
        self.f.enqueue.assert_not_called()
        self.f.db.after_commit.add.call_args.args[0]()
        self.f.enqueue.assert_called_once_with(M+".notification_dispatch.notify_settlement",
                queue="short",name="T",expected_status="Employee Payable")

    def test_stale_settlement_job_does_not_send(self):
        from qorg.tests.test_qorg143_security_remediation import Doc
        self.f.get_doc.return_value=Doc(docstatus=1,qorg_settlement_status="Settled")
        self.m._custom_notification=Mock()
        self.m.notify_settlement("T","Employee Payable")
        self.m._custom_notification.assert_not_called()
        self.f.get_doc.return_value.qorg_settlement_status="Employee Payable"
        self.m.notify_settlement("T","Employee Payable")
        self.m._custom_notification.assert_called_once()

    def test_zero_due_days_is_not_five(self):
        self.assertEqual(str(self.m.report_due_date("2026-12-29",0)),"2026-12-29")
        self.assertEqual(str(self.m.report_due_date("2026-12-29",None)),"2027-01-03")

    def test_permission_filter_checks_native_and_user_permissions(self):
        import sys
        from unittest.mock import patch
        from qorg.tests.test_qorg143_security_remediation import Doc, mod
        self.f.get_all.return_value=[Record(name=u,email=u+"@example.com") for u in ("allowed","denied","other-company")]
        self.f.has_permission=Mock(side_effect=lambda *a,**k:k["user"]!="denied")
        with patch.dict(sys.modules,{"frappe.permissions":mod("frappe.permissions",
                has_user_permission=lambda doc,user,ptype:user!="other-company")}):
            self.assertEqual(self.m.permitted_email_recipients(Doc(doctype="Travel Request"),
                ["allowed@example.com","denied@example.com","other-company@example.com","external@example.com"]),
                ["allowed@example.com"])

    def test_missing_report_respects_existing_report_and_reminder(self):
        import sys
        from unittest.mock import patch
        from qorg.tests.test_qorg143_security_remediation import Doc, mod
        self.f.get_cached_doc=Mock(return_value=Doc(require_report=1,report_due_days=0))
        self.f.get_all.return_value=["T"]
        self.f.get_doc.return_value=Doc(name="T",doctype="Travel Request",docstatus=1,company="C",
                qorg_returned=1,qorg_actual_return="2026-12-29 08:00:00")
        self.m._custom_notification=Mock(return_value=True)
        self.f.db.exists.return_value=True
        with patch.dict(sys.modules,{M+".settings":mod(M+".settings",travel_settings=lambda c:{"enabled":True})}):
            self.m.remind_missing_travel_reports()
            self.m._custom_notification.assert_not_called()
            self.f.db.exists.return_value=False
            self.m.remind_missing_travel_reports()
            self.m._custom_notification.assert_called_once()
            self.f.db.set_value.assert_called_once()
            self.f.get_doc.return_value.qorg_missing_report_reminder_on="2026-12-29"
            self.m.remind_missing_travel_reports()
            self.m._custom_notification.assert_called_once()


class ResultSplitTests(Base):
    def setUp(self):
        super().setUp()
        self.helper = load(M+".notify_setup","employee_mobility/notify_setup.py")
        self.config = load(M+".notifications","employee_mobility/notifications.py")
        self.spec = next(s for s in self.config.NOTIFICATIONS if s["name"]=="Time Result")
        self.doc = Record(module="QOrg", is_standard=0, document_type=self.spec["doctype"],
            condition_type="Python", channel="Email", subject=self.spec["subject"],
            message=self.spec["message"], recipients=list(self.spec["recipients"]),
            **self.config.LEGACY_TRIGGERS["Time Result"])

    def test_stock_result_can_split(self):
        self.assertTrue(self.config._can_split_result(self.doc,self.spec))

    def test_custom_recipient_or_message_preserved(self):
        self.doc["message"]="Custom content"
        self.assertFalse(self.config._can_split_result(self.doc,self.spec))
        self.doc["message"]=self.spec["message"]
        self.doc["recipients"]=[{"receiver_by_role":"HR Manager"}]
        self.assertFalse(self.config._can_split_result(self.doc,self.spec))
