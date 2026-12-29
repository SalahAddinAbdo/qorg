"""Source-level regression coverage for HRMS v16 readiness and transaction hooks."""
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_remediation import load
from qorg.tests.test_qorg143_security_remediation import Base, Doc, mod

LIFE = "qorg.qorg.employee_lifecycle"
GATE = "qorg.qorg.enterprise_foundation.feature_gates"


class NativeReadinessTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load(LIFE+".activation", "employee_lifecycle/activation.py")
        self.employee = Doc(("holiday_list","payroll_cost_center"), name="E", company="C",
                            status="Active", date_of_joining="2026-01-01")

    def test_uses_native_holiday_assignment_resolver(self):
        resolve = Mock(return_value="HL")
        with patch.dict(sys.modules, {"hrms.utils.holiday_list": mod("holiday_list", get_holiday_list_for_employee=resolve)}):
            self.assertEqual(self.m._holiday_list(self.employee, "2026-04-01"), "HL")
        resolve.assert_called_once_with("E", raise_exception=False, as_on="2026-04-01")

    def test_older_schema_uses_legacy_holiday_list(self):
        self.f.db.exists.return_value = False
        self.employee.holiday_list = "Legacy"
        self.assertEqual(self.m._holiday_list(self.employee, "2026-04-01"), "Legacy")

    def test_payroll_assignment_cost_centers_take_precedence(self):
        self.employee.payroll_cost_center = "Legacy"
        self.f.get_doc.return_value = Doc(payroll_cost_centers=[Doc(cost_center="CC1"), Doc(cost_center="CC2")])
        self.assertEqual(self.m._payroll_cost_centers(self.employee, "SSA"), ["CC1","CC2"])

    def test_department_default_cost_center(self):
        self.employee.department = "D"
        self.f.get_meta.return_value = Doc(("payroll_cost_center",)).meta
        self.f.db.get_value.return_value = "Department CC"
        self.assertEqual(self.m._payroll_cost_centers(self.employee, None), ["Department CC"])

    def test_expiring_signed_contract_remains_eligible(self):
        contract = Doc(("is_signed",), name="C1", docstatus=0, qorg_employee="E",
                       qorg_company="C", qorg_contract_type="Employment Contract",
                       qorg_lifecycle_status="Expiring", start_date="2026-01-01",
                       end_date="2026-12-31", is_signed=1)
        self.assertTrue(self.m._employment_check(self.employee, contract, None).ready)
        contract.qorg_lifecycle_status = "Expired"
        self.assertFalse(self.m._employment_check(self.employee, contract, None).ready)


class ReadinessEventsTests(Base):
    def setUp(self):
        super().setUp()
        self.f.flags = SimpleNamespace(in_migrate=False, in_install=False)
        self.f.local = SimpleNamespace()
        self.f.get_meta.return_value = Doc(("qorg_service_readiness_json",)).meta
        self.f.enqueue = Mock()
        self.m = load(LIFE+".readiness_events", "employee_lifecycle/readiness_events.py")

    def test_native_events_collect_old_and_new_and_deduplicate(self):
        old = Doc(doctype="Shift Assignment", employee="A")
        current = Doc(doctype="Shift Assignment", employee="B", get_doc_before_save=lambda: old)
        self.m.refresh_employee = Mock()
        self.m.source_changed(current)
        self.m.source_changed(current)
        self.f.db.before_commit.add.assert_called_once()
        self.m.refresh_employee.assert_not_called()
        self.f.db.before_commit.add.call_args.args[0]()
        self.assertEqual([x.args[0] for x in self.m.refresh_employee.call_args_list], ["A","B"])

    def test_company_holidays_use_after_commit_background_job(self):
        old = Doc(doctype="Holiday List Assignment", applicable_for="Company", assigned_to="C")
        current = Doc(old.keys(), **old)
        current.get_doc_before_save = lambda: old
        self.m.source_changed(current)
        self.f.enqueue.assert_called_once_with(self.m.refresh_company, queue="long",
                                               enqueue_after_commit=True, company="C")

    def test_disabled_company_does_not_change_employee(self):
        self.f.db.get_value.return_value = "C"
        evaluate = Mock()
        with patch.dict(sys.modules, {
            GATE: mod(GATE, company_gate_enabled=lambda *a:False),
            LIFE+".documents":mod("documents", evaluate_readiness_with_documents=evaluate),
        }):
            self.m.refresh_employee("E")
        evaluate.assert_not_called()

    def test_schema_not_provisioned_during_migration(self):
        self.f.flags.in_migrate = True
        self.m.queue_employee("E")
        self.f.db.before_commit.add.assert_not_called()


class NativeOnboardingLinksTests(Base):
    def setUp(self):
        super().setUp()
        self.u.add_months = Mock()
        self.m = load(LIFE+".service", "employee_lifecycle/service.py")
        self.notice = Doc(name="WC", job_offer="O", job_applicant="A", company="C", actual_commencement_date="2026-01-01")

    def test_existing_native_onboarding_found_by_offer(self):
        self.f.db.get_value.return_value = "ON"
        self.f.get_doc.return_value = Doc(docstatus=1, job_offer="O", company="C")
        self.assertEqual(self.m.create_or_link_onboarding(self.notice, "E"), ("ON", False, None))
        self.assertEqual(self.f.db.get_value.call_args.args[1]["job_offer"], "O")

    def test_explicit_onboarding_for_another_company_is_rejected(self):
        from qorg.tests.test_qorg143_security_remediation import Denied
        self.notice.onboarding = "ON"
        self.f.get_doc.return_value = Doc(docstatus=1, job_offer="O", company="Other")
        with self.assertRaises(Denied):
            self.m.create_or_link_onboarding(self.notice, "E")

    def test_new_employee_gets_native_job_offer_and_applicant(self):
        self.m._get_optional_doc = Mock(return_value=None)
        values = self.m._employee_values(self.notice)
        self.assertEqual((values["job_offer"],values["job_applicant"]), ("O","A"))

    def test_new_onboarding_includes_native_offer(self):
        self.f.db.get_value.return_value = None
        self.f.new_doc = Mock(return_value=Doc(("employee", "job_offer", "job_applicant"), name="ON", insert=Mock()))
        self.f.get_doc.return_value = Doc(name="E", employee_name="Employee", company="C")
        self.m._missing_required_fields = Mock(return_value=[])
        result = self.m.create_or_link_onboarding(self.notice, "E")
        self.assertEqual(result, ("ON", True, None))
        self.assertEqual((self.f.new_doc.return_value.job_offer,self.f.new_doc.return_value.job_applicant),("O","A"))
