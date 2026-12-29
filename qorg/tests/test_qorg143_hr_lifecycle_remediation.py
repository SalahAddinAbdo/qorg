"""Local branch-level tests. Frappe APIs are mocked; these are not site tests."""
import json
import sys
import unittest
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod
from qorg.tests.test_qorg143_remediation import Record, load

LIFE = "qorg.qorg.employee_lifecycle"
GATE = "qorg.qorg.enterprise_foundation.feature_gates"
RECRUIT = "qorg.qorg.recruitment_extensions"
MOBILITY = "qorg.qorg.employee_mobility"


class ActivationTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load(LIFE+".activation", "employee_lifecycle/activation.py")
        self.emp = Doc(("qorg_payroll_effective_date", "qorg_activated_services_json", "qorg_service_activated_on"),
                       name="EMP-1", company="C1", status="Active", date_of_joining="2026-01-01")
        self.contract = Doc(("is_signed",), name="C1", docstatus=0, qorg_employee="EMP-1",
                            qorg_contract_type="Employment Contract", qorg_company="C1", qorg_lifecycle_status="Active",
                            is_signed=1, start_date="2026-01-01", end_date="2026-12-31")
        self.f.get_doc.return_value = self.emp

    def test_leave_assignment_ended(self):
        self.f.get_meta.return_value = Doc(("effective_from","effective_to")).meta
        self.f.get_all.return_value = [Record(name="L1",effective_to="2026-04-01")]
        self.assertIsNone(self.m._effective_assignment("Leave Policy Assignment","EMP-1","2026-04-02"))
        self.assertEqual("L1",self.m._effective_assignment("Leave Policy Assignment","EMP-1","2026-04-01"))

    def test_shift_requires_active_and_covering_date(self):
        self.f.get_meta.return_value = Doc(("start_date","end_date","status")).meta
        self.f.get_all.return_value = [Record(name="S1",end_date=None)]
        self.assertEqual("S1",self.m._effective_assignment("Shift Assignment","EMP-1","2026-05-01"))
        filters = self.f.get_all.call_args.kwargs["filters"]
        self.assertEqual(filters["status"],"Active")
        self.assertEqual(filters["start_date"],["<=","2026-05-01"])

    def test_contract_other_employee_blocked(self):
        self.contract.qorg_employee="EMP-X"
        result=self.m._employment_check(self.emp,self.contract,None)
        self.assertFalse(result.ready)
        self.assertTrue(any("belong" in x for x in result.blockers))

    def test_contract_other_company_blocked(self):
        self.contract.qorg_company="C2"
        self.assertFalse(self.m._employment_check(self.emp,self.contract,None).ready)

    def test_date_boundaries(self):
        self.emp.relieving_date="2026-06-01"
        self.assertTrue(self.m._date_blockers(self.emp,self.contract,"2026-06-02"))
        self.assertFalse(self.m._date_blockers(self.emp,self.contract,"2026-06-01"))
        self.contract.start_date="2026-02-01"
        self.assertTrue(self.m._date_blockers(self.emp,self.contract,"2026-01-15"))

    def test_activation_evaluates_proposed_date_before_write(self):
        evaluation=Mock(return_value=Record(services={"payroll": self.m.ServiceCheck("payroll",False,blockers=["Expired assignment"])}))
        with patch.dict(sys.modules,{GATE:mod(GATE,company_gate_enabled=lambda *a:True),
            LIFE+".documents": mod(LIFE+".documents",evaluate_readiness_with_documents=evaluation)}), patch.object(self.m,"_employment_contract",return_value=self.contract):
            with self.assertRaises(Denied):
                self.m.activate_ready_services("EMP-1",["payroll"],{"payroll":"2026-05-01"})
        self.assertEqual(evaluation.call_args.kwargs["effective_dates"],{"payroll":"2026-05-01"})
        self.f.db.set_value.assert_not_called()

    def test_activation_records_confirmation_even_for_prefilled_date(self):
        self.emp.qorg_payroll_effective_date="2026-05-01"
        evaluation=Mock(return_value=Record(services={"payroll":self.m.ServiceCheck("payroll",True)}))
        with patch.dict(sys.modules,{GATE:mod(GATE,company_gate_enabled=lambda *a:True),
            LIFE+".documents":mod(LIFE+".documents",evaluate_readiness_with_documents=evaluation)}), patch.object(self.m,"_employment_contract",return_value=self.contract):
            result=self.m.activate_ready_services("EMP-1",["payroll"])
        self.assertEqual(result["activated"],["payroll"])
        self.assertEqual(json.loads(self.f.db.set_value.call_args.args[2]["qorg_activated_services_json"]),["payroll"])

    def test_activation_rejects_date_override(self):
        self.emp.qorg_payroll_effective_date="2026-05-01"
        with patch.dict(sys.modules,{GATE:mod(GATE,company_gate_enabled=lambda *a:True),
            LIFE+".documents":mod(LIFE+".documents",evaluate_readiness_with_documents=Mock())}), patch.object(self.m,"_employment_contract",return_value=self.contract):
            with self.assertRaises(Denied):
                self.m.activate_ready_services("EMP-1",["payroll"],{"payroll":"2026-05-02"})
        self.f.db.set_value.assert_not_called()

    def test_readiness_does_not_mark_activated_without_confirmation(self):
        fields=tuple("qorg_"+x+"_effective_date" for x in ("employment","payroll","attendance","leave"))
        emp=Doc(fields+("qorg_service_activation_status",),name="EMP-1",**{f:"2026-01-01" for f in fields})
        result=self.m.ReadinessResult(emp.name,"today",{x:self.m.ServiceCheck(x,True) for x in ("employment","payroll","attendance","leave")})
        self.m._persist_readiness(emp,result)
        self.assertEqual(self.f.db.set_value.call_args.args[2]["qorg_service_activation_status"],"Ready")

    def test_confirmed_effective_date_cannot_be_changed_directly(self):
        doc=Doc(("qorg_activated_services_json","qorg_payroll_effective_date"),
                qorg_activated_services_json='["payroll"]',qorg_payroll_effective_date="2026-05-02")
        doc.get_doc_before_save=Mock(return_value=Doc(qorg_activated_services_json='["payroll"]',
                qorg_payroll_effective_date="2026-05-01"))
        with self.assertRaises(Denied):
            self.m.protect_activation_confirmation(doc)



class SeparationTests(Base):
    def setUp(self):
        super().setUp()
        self.m=load(LIFE+".separation_clearance.services","employee_lifecycle/separation_clearance/services.py")
        self.m.company_gate_enabled=lambda *a:True

    def test_paid_advance_is_not_settled(self):
        with patch.object(self.m,"_rows",return_value=[Record(name="ADV",docstatus=1,status="Paid",paid_amount=100)]):
            self.assertEqual(self.m._open("Employee Advance","EMP"),"ADV")

    def test_claimed_returned_advance_is_settled(self):
        with patch.object(self.m,"_rows",return_value=[Record(name="ADV",docstatus=1,status="Partly Claimed and Returned",paid_amount=100,claimed_amount=70,return_amount=30)]):
            self.assertIsNone(self.m._open("Employee Advance","EMP"))

    def test_approved_expense_is_not_paid(self):
        with patch.object(self.m,"_rows",return_value=[Record(name="EXP",docstatus=1,status="Approved")]):
            self.assertEqual(self.m._open("Expense Claim","EMP"),"EXP")

    def test_linked_final_statement_submission_not_payment(self):
        self.f.get_doc.return_value=Doc(employee="EMP",status="Submitted",docstatus=1)
        self.assertEqual(self.m._linked_pending("Full and Final Statement","EMP","FFS",True,{"Paid"},True),("FFS",True))

    def test_linked_historical_record_not_accepted(self):
        self.f.get_doc.return_value=Doc(employee="EMP",status="Paid",docstatus=1,relieving_date="2025-12-31")
        self.assertEqual(self.m._linked_pending("Full and Final Statement","EMP","FFS",True,{"Paid"},True,"2026-12-31"),("FFS",True))

    def test_required_record_not_linked(self):
        self.assertEqual(self.m._linked_pending("Exit Interview","EMP",None,True,{"Completed"},True),(None,True))

    def test_offboarding_submission_does_not_require_clearance(self):
        doc=Doc(doctype="Employee Separation",employee="EMP",docstatus=1,boarding_status="In Progress")
        doc.get_doc_before_save=Mock(return_value=None)
        with patch.object(self.m,"refresh",return_value={"advance":"ADV"}):
            self.m.validate_employee_clearance(doc)

    def test_closeout_rejects_remaining_obligations(self):
        doc=Doc(employee="EMP",custom_last_working_date="2026-12-31")
        with self.assertRaises(Denied):
            self.m._assert_clear(doc,{"advance":"ADV"})

    def test_missing_date_blocks_closeout(self):
        with self.assertRaises(Denied):
            self.m._assert_clear(Doc(employee="EMP"),{})

    def test_date_from_employee_not_boarding_start(self):
        doc=Doc(("custom_last_working_date","boarding_begins_on"),employee="EMP",boarding_begins_on="2026-12-01")
        self.f.db.get_value.return_value="2026-12-31"
        self.m._sync_dates(doc)
        self.assertEqual(doc.custom_last_working_date,"2026-12-31")

    def test_create_defaults_does_not_insert(self):
        with patch.object(self.m,"_clearance_doc",return_value=Doc(employee="EMP")):
            self.assertEqual(self.m.create_exit_interview("Employee Separation","SEP"),{"defaults":{"employee":"EMP"}})
        self.f.get_doc.assert_not_called()


    def test_unassigned_user_cannot_complete_clearance_item(self):
        row=Doc(name="I1",status="Completed",responsible_user="bob")
        doc=Doc(custom_clearance_items=[row])
        doc.get_doc_before_save=Mock(return_value=Doc(custom_clearance_items=[Doc(name="I1",status="Pending",responsible_user="alice")]))
        with self.assertRaises(Denied):
            self.m._validate_clearance_items(doc)

    def test_assigned_user_completion_stamped_by_server(self):
        row=Doc(name="I1",status="Completed",responsible_user="alice",completed_by="bob")
        doc=Doc(custom_clearance_items=[row])
        doc.get_doc_before_save=Mock(return_value=Doc(custom_clearance_items=[Doc(name="I1",status="Pending",responsible_user="alice")]))
        self.m._validate_clearance_items(doc)
        self.assertEqual(row.completed_by,"alice")

    def test_exit_interview_native_retention_and_confirmation(self):
        self.f.get_doc.return_value=Doc(employee="EMP",status="Completed",docstatus=1,
            employee_status="Employee Retained")
        args=("Exit Interview","EMP","EXIT",True,{"Completed"},True)
        self.assertEqual(self.m._linked_pending(*args),("EXIT",True))
        self.f.get_doc.return_value.employee_status=None
        self.assertEqual(self.m._linked_pending(*args),("EXIT",True))
        self.f.get_doc.return_value.employee_status="Exit Confirmed"
        self.assertEqual(self.m._linked_pending(*args),(None,False))

    def test_assignee_cannot_remove_required_item_or_assign_self(self):
        prev=Doc(name="I1",required=1,status="Pending",responsible_user="bob")
        doc=Doc(custom_clearance_items=[])
        doc.get_doc_before_save=Mock(return_value=Doc(custom_clearance_items=[prev]))
        with self.assertRaises(Denied):
            self.m._validate_clearance_items(doc)
        doc.custom_clearance_items=[Doc(name="I1",required=1,status="Completed",responsible_user="alice")]
        with self.assertRaises(Denied):
            self.m._validate_clearance_items(doc)

    def test_closed_clearance_is_immutable_until_reopened(self):
        self.f.get_roles.return_value=["HR Manager"]
        prev=Doc(name="I1",required=1,status="Completed",responsible_user="alice")
        doc=Doc(custom_clearance_items=[Doc(name="I1",required=0,status="Completed",responsible_user="alice")])
        doc.get_doc_before_save=Mock(return_value=Doc(custom_overall_clearance_status="Completed",custom_clearance_items=[prev]))
        with self.assertRaises(Denied):
            self.m._validate_clearance_items(doc)



class OnboardingTests(Base):
    def setUp(self):
        super().setUp()
        self.u.flt=lambda v,p=None:round(float(v or 0),p) if p is not None else float(v or 0)
        settings=Record(require_activity_verification=True,require_mandatory_activity_evidence=False,allow_assigned_user_reopen=False,require_mandatory_onboarding=True)
        with patch.dict(sys.modules,{RECRUIT+".settings":mod(RECRUIT+".settings",get_settings=lambda:settings)}):
            self.m=load(RECRUIT+".onboarding","recruitment_extensions/onboarding.py")
        self.m.company_gate_enabled=lambda *a:True
        self.before=Doc(name="ROW",qorg_assigned_user="alice",qorg_completion_percent=0,qorg_is_mandatory=1)
        self.row=Doc(name="ROW",qorg_assigned_user="alice",qorg_completion_percent=0,qorg_is_mandatory=1)
        # as_dict copies actual fields, excluding mocked document members
        self.row.as_dict=lambda:{k:v for k,v in self.row.items() if k not in ("meta","flags","is_new","check_permission","as_dict")}
        self.doc=Doc(("qorg_completion_percent",),activities=[self.row])
        self.doc.get_doc_before_save=Mock(return_value=Doc(activities=[self.before]))

    def test_assigned_user_cannot_add_row(self):
        self.doc.activities.append(Doc(name="NEW"))
        with self.assertRaises(Denied):
            self.m.validate_onboarding(self.doc)

    def test_assigned_user_cannot_remove_row(self):
        self.doc.activities=[]
        with self.assertRaises(Denied):
            self.m.validate_onboarding(self.doc)

    def test_assigned_user_cannot_self_verify(self):
        self.row.qorg_verified_by="alice"
        with self.assertRaises(Denied):
            self.m.validate_onboarding(self.doc)

    def test_unverified_activity_does_not_reach_full_readiness(self):
        self.row.qorg_completion_percent=100
        self.m.validate_onboarding(self.doc)
        self.assertEqual(self.row.qorg_activity_status,"Submitted for Verification")
        self.assertLess(self.doc.qorg_completion_percent,100)

    def test_hr_verifies_existing_completed_work(self):
        self.f.get_roles.return_value=["HR Manager"]
        self.row.qorg_completion_percent=self.before.qorg_completion_percent=100
        self.row.qorg_verified_by="someone"
        self.m.validate_onboarding(self.doc)
        self.assertEqual(self.row.qorg_verified_by,"alice")
        self.assertEqual(self.doc.qorg_completion_percent,100)


class BalanceTests(Base):
    def setUp(self):
        super().setUp()
        self.policy=Record(name="P",include_pending=1)
        self.usage=Record(period_start="2026-12-01",period_end="2026-12-31",used_minutes=50,pending_minutes=10)
        with patch.dict(sys.modules,{MOBILITY+".policy":mod(MOBILITY+".policy",evaluate_policy=lambda *a:(self.usage,[]),resolve_policy=lambda *a:self.policy,snapshot=lambda *a:"{}")}):
            self.m=load(MOBILITY+".services","employee_mobility/services.py")
        self.doc=Doc(name="TP",employee="EMP",permission_type="T",permission_date="2026-12-26",requested_minutes=20)
        self.f.db.get_value.return_value=1

    def test_ledger_does_not_double_deduct_reconciled_usage(self):
        with patch.object(self.m,"get_balance",return_value=60),patch.object(self.m,"reserved_minutes",return_value=10):
            self.m.apply_policy(self.doc)
        self.assertEqual(self.doc.balance_after,30)

    def test_insufficient_balance_rejected(self):
        with patch.object(self.m,"get_balance",return_value=25),patch.object(self.m,"reserved_minutes",return_value=10):
            with self.assertRaises(Denied):
                self.m.apply_policy(self.doc)

    def test_nonbalance_permission_does_not_consume_balance(self):
        self.f.db.get_value.return_value=0
        with patch.object(self.m,"get_balance",return_value=25),patch.object(self.m,"reserved_minutes") as reserved:
            self.m.apply_policy(self.doc)
        reserved.assert_not_called()
        self.assertEqual(self.doc.balance_after,25)

    def test_reservations_exclude_already_posted_ledger(self):
        self.f.db.sql.return_value=[10]
        self.assertEqual(self.m.reserved_minutes(self.doc,True),10)
        self.assertIn("not exists",self.f.db.sql.call_args.args[0])
        self.assertIn("l.docstatus=1",self.f.db.sql.call_args.args[0])

    def test_legacy_reversal_excluded_from_balance(self):
        self.f.db.sql.return_value=[30]
        self.assertEqual(self.m.get_balance("EMP","T","2026-12-26","C1"),30)
        self.assertIn("original.docstatus=2",self.f.db.sql.call_args.args[0])


class ReconciliationTests(Base):
    def setUp(self):
        super().setUp()
        from datetime import datetime,timedelta
        self.u.get_datetime=lambda v: v if isinstance(v,datetime) else datetime.fromisoformat(v)
        self.u.add_to_date=lambda v,minutes=0,**kw:self.u.get_datetime(v)+timedelta(minutes=minutes)
        self.compute=Mock(return_value={"reconciliation_status":"Matched","chargeable_minutes":0,"excess_minutes":0})
        self.post=Mock(return_value=None)
        with patch.dict(sys.modules,{
            MOBILITY+".actions":mod(MOBILITY+".actions"),
            MOBILITY+".reconcile":mod(MOBILITY+".reconcile",compute=self.compute),
            MOBILITY+".services":mod(MOBILITY+".services",post_reconciled_usage=self.post)
        }):
            self.m=load(MOBILITY+".api","employee_mobility/api.py")
        self.doc=Doc(name="TP",doctype="Employee Time Permission",docstatus=1,
            approved_minutes=30,timing="Late Arrival",reconciliation_status="Pending",shift_type="SHIFT",shift_end="2026-12-25 17:00",
            policy_snapshot='{"excess_treatment":"Payroll Deduction"}')
        self.doc.db_set=Mock()
        self.f.get_doc.return_value=self.doc
        self.f.get_roles.return_value=["HR Manager"]
        self.f.db.get_value.return_value=0

    def test_zero_chargeable_minutes_remains_zero(self):
        self.m.reconcile("TP")
        self.post.assert_called_once_with(self.doc,0)

    def test_excess_not_charged_to_balance_and_payroll(self):
        self.compute.return_value={"reconciliation_status":"Exceeded","chargeable_minutes":50,"excess_minutes":20}
        result=self.m.reconcile("TP")
        self.post.assert_called_once_with(self.doc,30)
        self.assertEqual(result["treatment"],"Payroll Deduction")
        self.assertEqual(result["permission_status"],"Action Pending")
        self.assertNotIn("workflow_state", result)
        self.doc.db_set.assert_called_once_with(result, notify=True)

    def test_other_user_cannot_reconcile(self):
        self.f.get_roles.return_value=[]
        with self.assertRaises(Denied):
            self.m.reconcile("TP")
        self.post.assert_not_called()

    def test_completed_reconciliation_is_idempotent_even_without_ledger(self):
        self.doc.reconciliation_status="Matched"
        self.assertEqual(self.m.reconcile("TP")["status"],"already_reconciled")
        self.compute.assert_not_called()

    def test_activation_confirmation_not_forgeable(self):
        m=load(LIFE+".activation","employee_lifecycle/activation.py")
        doc=Doc(("qorg_activated_services_json",),qorg_activated_services_json='["payroll"]')
        doc.get_doc_before_save=Mock(return_value=Doc(qorg_activated_services_json=None))
        with self.assertRaises(Denied):
            m.protect_activation_confirmation(doc)


if __name__=="__main__":
    unittest.main()
