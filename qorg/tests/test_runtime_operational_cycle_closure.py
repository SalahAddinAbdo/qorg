"""Exercise the participation records together on the disposable CI site."""
import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from qorg.tests import test_runtime_readiness as readiness


class TestRuntimeOperationalCycleClosure(IntegrationTestCase):
    def setUp(self):
        super().setUp()
        if frappe.local.site != "qorg-ci.localhost" or not frappe.conf.get("qorg_isolated_runtime_tests"):
            self.skipTest("Requires the explicitly designated disposable QOrg CI site.")
        frappe.set_user("Administrator")

    def test_participation_selection_hours_evaluation_and_certificate(self):
        from qorg.qorg.volunteer_management import api

        company = readiness.TestRuntimeReadiness._prepare_stock_company(self)
        supervisor = readiness.TestRuntimeReadiness._active_employee(self, company)
        for dt in ("External Opportunity", "External Person", "Participation Application",
                   "Participation Engagement", "Participation Service Log", "Participation Evaluation",
                   "Participation Certificate"):
            for name in frappe.get_all("Workflow", filters={"document_type": dt, "is_active": 1}, pluck="name"):
                frappe.db.set_value("Workflow", name, "is_active", 0)
            frappe.clear_cache(doctype=dt)

        for suffix, value in {
            "max_daily_hours": 8, "max_weekly_hours": 40, "require_agreement": 0,
            "require_code": 0, "require_safeguarding": 0, "require_learning_objectives": 0,
            "require_midterm": 0, "require_final": 1, "require_evidence": 0,
            "require_supervisor_verification": 1, "allow_overachievement": 0,
            "block_pending_clearance": 1, "require_decision_rationale": 0,
        }.items():
            frappe.db.set_single_value("HR Settings", "qorg_participation_" + suffix, value)
        frappe.clear_document_cache("HR Settings", "HR Settings")

        key = frappe.generate_hash(length=10)
        typ = frappe.db.get_value("External Opportunity Type", {"behavior_code": "Volunteering"}, "name")
        self.assertTrue(typ)
        opportunity = frappe.get_doc({
            "doctype": "External Opportunity", "opportunity_title": "CI participation " + key,
            "opportunity_type": typ, "company": company, "status": "Published",
            "opening_date": add_days(today(), -2), "closing_date": add_days(today(), 7),
            "publish_on_website": 1, "allow_external_applications": 1,
            "summary": "CI participation", "description": "CI participation",
            "expected_start_date": today(), "expected_end_date": add_days(today(), 7),
            "qorg_participation_type": "Volunteer", "qorg_number_of_positions": 1,
            "qorg_screening_weight": 20, "qorg_assessment_weight": 80,
            "qorg_supervisor": supervisor, "qorg_expected_hours": 20,
        }).insert()
        person = frappe.get_doc({
            "doctype": "External Person", "full_name": "CI Participant " + key,
            "primary_email": key + "@example.invalid", "privacy_consent": 1,
        }).insert()
        application = frappe.get_doc({
            "doctype": "Participation Application", "external_person": person.name,
            "opportunity": opportunity.name, "profile_review_confirmed": 1,
        }).insert()
        with self.assertRaisesRegex(frappe.ValidationError, "selected applications"):
            api.create_engagement(application.name)
        application.update({"status": "Selected", "final_decision": "Selected",
                            "selection_priority": 1, "decision_rationale": "CI selection"})
        application.save()
        name = api.create_engagement(application.name)
        self.assertEqual(api.create_engagement(application.name), name)
        engagement = frappe.get_doc("Participation Engagement", name)
        engagement.safeguarding_clearance_status = "Cleared"
        engagement.submit()
        self.assertEqual(engagement.status, "Active")

        def new_log(hours):
            return frappe.get_doc({
                "doctype": "Participation Service Log", "engagement": name,
                "service_date": today(), "hours": hours, "activity": "CI service",
            })
        first = new_log(5).insert()
        with self.assertRaisesRegex(frappe.ValidationError, "Total service hours for this day"):
            new_log(4).insert()
        first.status = "Verified"
        first.verified_by = "Guest"
        first.save()
        self.assertEqual(first.verified_by, "Administrator")
        self.assertEqual(float(engagement.reload().completed_hours), 5)
        pending = new_log(2).insert()
        with self.assertRaisesRegex(frappe.ValidationError, "pending service logs"):
            api.transition_engagement(name, "Complete")
        pending.status, pending.rejection_reason = "Rejected", "CI correction"
        pending.save()
        evaluation = frappe.get_doc("Participation Evaluation", api.create_evaluation(name, "Final"))
        self.assertEqual(evaluation.status, "Draft")
        evaluation.update({"status": "Completed", "performance_rating": 0,
                           "attendance_rating": 0, "learning_rating": 0,
                           "recommendation": "Complete Successfully"})
        evaluation.save()
        engagement.reload()
        self.assertEqual(engagement.latest_final_evaluation, evaluation.name)
        self.assertEqual(float(engagement.final_rating), 0)
        api.transition_engagement(name, "Complete")
        engagement.reload()
        self.assertEqual(engagement.status, "Completed")
        with self.assertRaisesRegex(frappe.ValidationError, "active submitted"):
            new_log(1).insert()
        certificate = frappe.get_doc({
            "doctype": "Participation Certificate", "engagement": name,
            "external_person": person.name, "participation_type": "Volunteer",
        }).insert()
        self.assertEqual(api.issue_certificate(name), certificate.name)
        certificate.reload()
        self.assertEqual(certificate.status, "Issued")
        self.assertEqual(float(certificate.hours_completed), 5)
        self.assertEqual(engagement.reload().certificate, certificate.name)
        certificate.status, certificate.revocation_reason = "Revoked", "CI revocation"
        certificate.save()
        self.assertFalse(engagement.reload().certificate_issued)
        replacement = api.issue_certificate(name)
        self.assertNotEqual(replacement, certificate.name)
        self.assertEqual(engagement.reload().certificate, replacement)
        readiness.TestRuntimeReadiness._assert_linked_journey(
            self, "participation_lifecycle", application, engagement, first, evaluation,
            frappe.get_doc("Participation Certificate", replacement))
