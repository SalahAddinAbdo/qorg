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

    def test_project_based_indirect_recovery_and_no_duplicate_closeout(self):
        """Use posted ERPNext GL, not synthetic source rows or a shared cost pool."""
        from qorg.qorg.shared_cost_allocation.engine import create_draft_reversal_entry
        from qorg.qorg.finance_period_control.budget_position import get_budget_position

        # Reuse the established real company/project/period/budget fixtures.
        self._prepare_stock_company = lambda: readiness.TestRuntimeReadiness._prepare_stock_company(self)
        self._active_employee = lambda company: readiness.TestRuntimeReadiness._active_employee(self, company)
        company, project, employee, department, period, root, leaves = readiness.TestRuntimeReadiness._ci_change_project(
            self, "Indirect Cycle", "CIIC")
        settings_name = frappe.db.get_value("Company Feature Settings", {"company":company}, "name")
        settings = frappe.get_doc("Company Feature Settings", settings_name) if settings_name else frappe.new_doc("Company Feature Settings")
        settings.update({"company":company,"enabled":1,"enable_shared_cost_allocation":1})
        settings.save()
        currency = frappe.db.get_value("Company",company,"default_currency")
        expense = frappe.db.get_value("Account",{"company":company,"root_type":"Expense","is_group":0,
            "account_currency":currency,"account_type":["not in",["Tax","Depreciation","Round Off"]]},"name")
        income = frappe.db.get_value("Account",{"company":company,"root_type":"Income","is_group":0,
            "account_currency":currency},"name")
        bank = frappe.db.get_value("Account",{"company":company,"account_type":"Cash","is_group":0,
            "account_currency":currency},"name")
        center = frappe.db.get_value("Cost Center",{"company":company,"is_group":0},"name")
        self.assertTrue(expense and income and bank and center)
        source = frappe.get_doc({"doctype":"Journal Entry","company":company,"posting_date":today(),
            "voucher_type":"Journal Entry","accounts":[
                {"account":expense,"debit_in_account_currency":50,"project":project,
                 "budget_line":leaves[0],"cost_center":center},
                {"account":bank,"credit_in_account_currency":50,"cost_center":center}]}).insert().submit()
        rule = frappe.get_doc({"doctype":"Shared Cost Allocation Rule","rule_name":"CI project-based recovery",
            "company":company,"effective_from":today(),"frequency":"On Demand",
            "allocation_category":"Indirect Cost Recovery","allocation_method":"Fixed Percentage",
            "indirect_base_method":"Eligible Direct Expense","source_cost_center":center,
            "source_selection_mode":"Filtered GL Entries","require_unassigned_project":1,
            "indirect_cost_expense_account":expense,"indirect_cost_recovery_account":income,
            "justification":"CI project expense is the recovery base",
            "rate_periods":[{"effective_from":today(),"indirect_cost_rate":10,
                             "eligible_base_method":"Eligible Direct Expense", "change_reason":"CI initial approved rate"}],
            "targets":[{"project":project,"cost_center":center,"budget_line":leaves[0],
                        "allocation_percentage":100,"allow_allocation":1}]}).insert().submit()

        def new_run(kind="Regular"):
            return frappe.get_doc({"doctype":"Shared Cost Allocation Run","allocation_rule":rule.name,
                "company":company,"period_start":today(),"period_end":today(),"posting_date":today(),"run_type":kind})

        run = new_run().insert()
        self.assertEqual(float(run.eligible_base_amount),50)
        self.assertEqual(float(run.allocated_amount),5)
        self.assertEqual(run.source_entry_count,1)
        run.submit()
        self.assertEqual(run.reload().run_status,"Journal Draft Created")
        self.assertEqual(get_budget_position(leaves[0])["pending_shared_costs"],5)
        frappe.get_doc("Journal Entry",run.journal_entry).submit()
        self.assertEqual(run.reload().run_status,"Posted")
        self.assertEqual(get_budget_position(leaves[0])["posted_actual"],55)
        # Even though the indirect journal does not consume a source GL row,
        # final closeout may not repeat the same regular recovery.
        duplicate = new_run("Final Closeout").insert()
        self.assertEqual(float(duplicate.eligible_base_amount),50)
        with self.assertRaisesRegex(frappe.ValidationError,"already covers"):
            duplicate.submit()
        duplicate.reload()
        frappe.delete_doc(duplicate.doctype,duplicate.name)
        reversal = create_draft_reversal_entry(run.name,posting_date=today(),reason="CI reverse indirect recovery")
        frappe.get_doc("Journal Entry",reversal).submit()
        self.assertEqual(run.reload().run_status,"Reversed")
        self.assertEqual(get_budget_position(leaves[0])["posted_actual"],50)
        self.assertEqual(get_budget_position(leaves[0])["pending_shared_costs"],0)
        self.assertEqual(source.reload().docstatus,1)
