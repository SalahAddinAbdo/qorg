"""Offline regression checks for participation lifecycle and service-hour guards."""
import sys
import unittest
from datetime import timedelta
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_remediation import fake_frappe, load, Record


class ValidationError(Exception):
    pass


class Row(Record):
    __setattr__ = dict.__setitem__

    def set(self, key, value):
        self[key] = value

    def check_permission(self, permission):
        pass

    def get_doc_before_save(self):
        return self.get("_previous")


class TestOperationalCycleClosure(unittest.TestCase):
    def setUp(self):
        self.frappe, utils = fake_frappe()
        self.frappe._ = lambda value: value
        self.frappe.throw = lambda value, *a: self.fail_validation(value)
        self.frappe.PermissionError = ValidationError
        self.frappe.session = Row(user="Administrator")
        utils.add_days = lambda value, days: value + timedelta(days=days)
        utils.now_datetime = Mock()
        scope = patch.dict(sys.modules, {"frappe": self.frappe, "frappe.utils": utils})
        scope.start()
        self.addCleanup(scope.stop)
        self.services = load("qorg.qorg.volunteer_management.services", "volunteer_management/services.py")
        self.services.settings = lambda: Row(
            maximum_hours_per_day=8, maximum_hours_per_week=40, allow_overachievement=0,
            require_supervisor_verification=1, require_service_log_evidence=0,
        )
        self.engagement = Row(name="E1", external_person="P1", docstatus=1, status="Active",
                              start_date="2026-06-01", end_date="2026-06-30", supervisor="EMP1")
        self.frappe.get_doc = Mock(return_value=self.engagement)
        self.frappe.db.exists.return_value = False
        self.frappe.db.get_value.return_value = 20
        self.frappe.db.sql.return_value = [(0,)]
        self.log = Row(name="L1", engagement="E1", external_person="FORGED", status="Draft",
                       service_date="2026-06-15", hours=4)

    @staticmethod
    def fail_validation(message):
        raise ValidationError(message)

    def test_daily_limit_is_cumulative(self):
        self.frappe.db.sql.return_value = [(5,)]
        with self.assertRaisesRegex(ValidationError, "Total service hours for this day"):
            self.services.validate_service_log(self.log)
        params = self.frappe.db.sql.call_args.args[1]
        self.assertEqual(params["excluded_statuses"], ("Rejected", "Cancelled"))
        self.assertEqual(params["name"], "L1")

    def test_identity_comes_from_engagement_and_limits_allow_exact_total(self):
        self.frappe.db.sql.side_effect = [[(4,)], [(36,)], [(16,)]]
        self.services.validate_service_log(self.log)
        self.assertEqual(self.log.external_person, "P1")
        self.assertEqual(self.log.supervisor, "EMP1")

    def test_completed_engagement_cannot_receive_log(self):
        self.engagement.status = "Completed"
        with self.assertRaisesRegex(ValidationError, "active submitted"):
            self.services.validate_service_log(self.log)

    def test_verified_hours_cannot_be_edited(self):
        self.log.status = "Verified"
        self.log._previous = Row(self.log, hours=3)
        with self.assertRaisesRegex(ValidationError, "Verified service data"):
            self.services.validate_service_log(self.log)

    def test_engagement_requires_selected_application(self):
        app = Row(name="A1", final_decision="Rejected", status="Rejected")
        self.frappe.get_doc.return_value = app
        with self.assertRaisesRegex(ValidationError, "selected application"):
            self.services.validate_engagement_source(Row(application="A1"))

    def test_engagement_rejects_wrong_identity_and_duplicate(self):
        self.frappe.get_doc.return_value = Row(name="A1", final_decision="Selected", status="Selected",
            external_person="P1", opportunity="O1", participation_type="Volunteer")
        self.frappe.db.get_value.return_value = "COMP"
        doc = Row(application="A1", external_person="P2", company="COMP")
        with self.assertRaisesRegex(ValidationError, "match its application"):
            self.services.validate_engagement_source(doc)
        doc.external_person = "P1"
        self.frappe.db.exists.return_value = "E1"
        with self.assertRaisesRegex(ValidationError, "already has an engagement"):
            self.services.validate_engagement_source(doc)

    def test_outside_engagement_dates(self):
        self.log.service_date = "2026-07-01"
        with self.assertRaisesRegex(ValidationError, "within the engagement period"):
            self.services.validate_service_log(self.log)
