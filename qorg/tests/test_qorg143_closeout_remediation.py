"""Batch 2 source-level regression tests; no Bench/database needed."""
import json
import sys
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_remediation import APP, Record, fake_frappe, load

BASE = "qorg.qorg."
FIN = BASE + "finance_budget_grants."
PM = BASE + "project_management."
SHARED = BASE + "shared_cost_allocation."
FOUNDATION = BASE + "enterprise_foundation."


def module(name, **attrs):
    obj = ModuleType(name)
    obj.__dict__.update(attrs)
    return obj


class CloseoutTests(unittest.TestCase):
    def setUp(self):
        self.frappe, self.utils = fake_frappe()
        self.frappe._ = lambda x: x
        self.frappe.whitelist = lambda **kwargs: lambda fn: fn
        self.frappe.throw = Mock(side_effect=ValueError)
        self.frappe.get_all = Mock(return_value=[])
        self.frappe.get_meta = Mock(return_value=SimpleNamespace(has_field=lambda f: True))
        self.frappe.db.exists.return_value = True
        self.frappe.db.count.return_value = 0
        self.settings = Mock(return_value=1)
        self.patcher = patch.dict(sys.modules, {
            "frappe": self.frappe, "frappe.utils": self.utils,
            "frappe.model.document": module("frappe.model.document", Document=object),
            FIN+"commitments": module(FIN+"commitments", get_open_commitments=lambda **kw: {}),
            FIN+"reconciliation": module(FIN+"reconciliation", audit_financial_integrity=lambda p: {}),
            FIN+"currency": module(FIN+"currency", append_exchange_audit=Mock(), prevent_locked_rate_change=Mock(), validate_agreement_currency=Mock()),
            BASE+"workflow.provisioning": module(BASE+"workflow.provisioning", has_active_workflow=lambda d:True),
            FOUNDATION+"effective_settings": module(FOUNDATION+"effective_settings", get_company_effective_setting=self.settings),
        })
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.fin = load(FIN+"closeout", "finance_budget_grants/closeout.py")

    def gate(self, *codes):
        self.fin.refresh_project_closeout = Mock(return_value={"status":"Blocked" if codes else "Passed", "checks":[{"code":c,"status":"Blocked"} for c in codes]})

    def doc(self, financial=0, grant=0):
        return Record(project="PRJ", financial_closeout_completed=financial, grant_closeout_completed=grant)

    def test_draft_incomplete_allowed(self):
        self.gate("OPEN_COMMITMENTS")
        self.fin.validate_project_closeout(self.doc())

    def test_final_blocks_even_unchecked(self):
        self.gate("OPEN_COMMITMENTS")
        with self.assertRaises(ValueError):
            self.fin.validate_project_closeout(self.doc(), final=True)

    def test_unfunded_final_requires_financial_confirmation(self):
        self.gate()
        with self.assertRaises(ValueError):
            self.fin.validate_project_closeout(self.doc(), final=True)
        self.fin.validate_project_closeout(self.doc(1), final=True)

    def test_funded_final_requires_grant_confirmation(self):
        self.gate()
        self.frappe.db.count.return_value = 1
        with self.assertRaises(ValueError):
            self.fin.validate_project_closeout(self.doc(1), final=True)
        self.fin.validate_project_closeout(self.doc(1,1), final=True)

    def test_financial_then_grant_no_circular_block(self):
        self.gate("GRANT_CLOSEOUT")
        self.fin.validate_project_closeout(self.doc(1))
        for doc in (self.doc(1,1), self.doc(1)):
            with self.assertRaises(ValueError):
                self.fin.validate_project_closeout(doc, final=True)

    def test_grant_before_financial_rejected(self):
        self.gate()
        with self.assertRaises(ValueError):
            self.fin.validate_project_closeout(self.doc(0,1))

    def test_paid_unsettled_and_unpaid_advance(self):
        self.frappe.get_cached_value=Mock(return_value="USD")
        self.frappe.get_all.return_value = [
            Record(name="A1",currency="USD",advance_amount=100, paid_amount=100, claimed_amount=20, return_amount=10),
            Record(name="A2",currency="USD",advance_amount=100, paid_amount=0, claimed_amount=0, return_amount=0),
            Record(name="A3",currency="USD",advance_amount=100, paid_amount=100, claimed_amount=70, return_amount=30),
        ]
        self.assertEqual(self.fin._unsettled_advances("PRJ"),170)

    def test_settled_advance(self):
        self.frappe.get_cached_value=Mock(return_value="USD")
        self.frappe.get_all.return_value = [Record(name="A1",currency="USD",advance_amount=100,paid_amount=100,claimed_amount=75,return_amount=25)]
        self.assertEqual(self.fin._unsettled_advances("PRJ"),0)

    def test_allocation_gate_uses_live_results_and_setting(self):
        service=load(SHARED+"closeout","shared_cost_allocation/closeout.py")
        service.refresh_allocation_closeout = Mock(return_value={"pending":1,"unrecovered":0})
        doc=Record(project="PRJ",status="Draft")
        self.frappe.db.get_value.return_value="COMP"
        service.validate_allocation_closeout(doc)
        with self.assertRaises(ValueError):
            service.validate_allocation_closeout(doc,final=True)
        self.settings.side_effect=lambda key,*a,**kw: 0 if key.startswith("require_") else 1
        service.validate_allocation_closeout(doc,final=True)

    def test_project_closeout_does_not_supersede_rules(self):
        service=load(SHARED+"closeout","shared_cost_allocation/closeout.py")
        service.lock_rules_after_closure(Record(project="P",status="Approved",docstatus=1))
        self.frappe.get_all.assert_not_called()

    def funding(self, old="Closing", new="Closed", balance=0, reports=()):
        controller=load(BASE+"doctype.funding_agreement.funding_agreement","doctype/funding_agreement/funding_agreement.py")
        doc=controller.FundingAgreement()
        doc.doctype="Funding Agreement"
        doc.status=new
        doc.refundable_balance=balance
        doc.closeout_completed=0
        doc.get=lambda k: reports if k=="reporting_schedule" else None
        doc.get_doc_before_save=lambda: Record(status=old, closeout_completed=0, reporting_schedule=list(reports))
        return doc

    def test_funding_existing_workflow_is_not_overwritten(self):
        workflow=load(FIN+"workflows", "finance_budget_grants/workflows.py")
        self.frappe.new_doc=Mock()
        self.assertEqual(workflow.provision_workflow(),"Funding Agreement Approval")
        self.frappe.new_doc.assert_not_called()
        self.frappe.db.exists.assert_called_once_with("Workflow","Funding Agreement Approval")

    def test_funding_new_workflow_uses_stable_template_name(self):
        workflow=load(FIN+"workflows", "finance_budget_grants/workflows.py")
        self.frappe.db.exists.side_effect=lambda dt, name: dt != "Workflow"
        self.frappe.get_doc=Mock()
        doc=Mock()
        self.frappe.new_doc=Mock(return_value=doc)
        self.assertEqual(workflow.provision_workflow(),"Funding Agreement Approval")
        self.assertEqual(doc.workflow_name,"Funding Agreement Approval")
        self.assertEqual(doc.document_type,"Funding Agreement")
        self.assertEqual(doc.is_active,0)
        self.assertEqual(doc.workflow_state_field,"status")
        self.assertEqual(doc.append.call_count,len(workflow.STATES)+len(workflow.TRANSITIONS))
        doc.insert.assert_called_once_with(ignore_permissions=True)

    def test_new_grant_commitment_requires_active_and_eligible(self):
        grant=load(PM+"grant_settings","project_management/grant_settings.py")
        self.frappe.get_doc=Mock(return_value=Record(name="FA",company="C",project="P",docstatus=1,
            status="Active",start_date="2026-01-01",end_date="2026-12-31",
            eligibility_start_date="2026-02-01",eligibility_end_date="2026-11-30"))
        self.assertEqual(grant.validate_funding_agreement("FA","C","P","2026-06-01",
            new_commitment=True,enforce_eligibility=True).name,"FA")
        for day in ("2026-01-15","2026-12-01"):
            with self.assertRaises(ValueError):
                grant.validate_funding_agreement("FA","C","P",day,new_commitment=True,enforce_eligibility=True)
        for status in ("Suspended","Closing","Closed","Cancelled"):
            self.frappe.get_doc.return_value["status"]=status
            with self.assertRaises(ValueError):
                grant.validate_funding_agreement("FA","C","P","2026-06-01",new_commitment=True)
        # A historical reference is not a new commitment.
        self.frappe.get_doc.return_value["status"]="Closed"
        self.assertEqual(grant.validate_funding_agreement("FA","C","P").name,"FA")

    def test_eligible_agreement_resolver_uses_active_eligible_window(self):
        grant=load(PM+"grant_settings","project_management/grant_settings.py")
        grant.grant_settings=lambda company: Record(enabled=True,agreement_behavior="Use Sole Eligible Agreement")
        self.frappe.get_all.return_value=[
            Record(name="A",start_date="2026-01-01",end_date="2026-12-31",
                   eligibility_start_date="2026-02-01",eligibility_end_date="2026-10-01"),
            Record(name="B",start_date="2026-01-01",end_date="2026-12-31",
                   eligibility_start_date="2026-07-01",eligibility_end_date="2026-12-01"),
        ]
        self.assertEqual(grant.resolve_funding_agreement("C","P","2026-06-15"),"A")
        self.assertEqual(self.frappe.get_all.call_args.kwargs["filters"]["status"],"Active")
        with self.assertRaises(ValueError):
            grant.resolve_funding_agreement("C","P","2026-08-15")

    def test_budget_line_requires_selected_grant_match(self):
        grant=load(PM+"grant_settings","project_management/grant_settings.py")
        self.frappe.get_doc=Mock(return_value=Record(project="P",funding_agreement="A"))
        self.frappe.db.get_value.return_value="C"
        self.assertEqual(grant.validate_budget_line("L","C","P","A").funding_agreement,"A")
        with self.assertRaises(ValueError):
            grant.validate_budget_line("L","C","P","B")

    def test_funding_amend_clears_generated_audit_before_native_link_checks(self):
        class NativeDocument:
            def set(self, field, value):
                setattr(self,field,value)
            def insert(self, *args, **kwargs):
                if self.exchange_rate_audit:
                    raise ValueError("cancelled audit link")
                self.checked_native_links=True
                return self
        with patch.dict(sys.modules, {"frappe.model.document":module("document",Document=NativeDocument)}):
            controller=load(BASE+"doctype.funding_agreement.funding_agreement","doctype/funding_agreement/funding_agreement.py")
            amended=controller.FundingAgreement()
            amended.exchange_rate_audit=[Record(reference_name="CANCELLED-FA")]
            self.assertIs(amended.insert(),amended)
            self.assertTrue(amended.checked_native_links)
            self.assertEqual(amended.exchange_rate_audit,[])

    def test_funding_native_transition_checks_submit_permission(self):
        doc=self.funding()
        controller=sys.modules[BASE+"doctype.funding_agreement.funding_agreement"]
        controller.has_active_workflow=lambda dt:False
        doc.check_permission=Mock(side_effect=ValueError)
        with self.assertRaises(ValueError):
            doc.before_update_after_submit()
        doc.check_permission.assert_called_once_with("submit")

    def test_funding_reference_lock_checks_only_live_records(self):
        doc=self.funding()
        doc.name="F-2"
        doc.agreement_reference="REF"
        doc.docstatus=0
        self.frappe.db.get_value.side_effect=["Funding Agreement", "F-1"]
        with self.assertRaises(ValueError):
            doc._validate_active_reference()
        self.frappe.db.get_value.assert_any_call("Funding Agreement",
            {"agreement_reference":"REF","name":["!=","F-2"],"docstatus":["<",2]},
            "name",for_update=True)

    def test_funding_closing_to_closed(self):
        doc=self.funding()
        doc.before_update_after_submit()
        self.assertEqual(doc.closeout_completed,1)

    def test_funding_active_to_closed_disallowed(self):
        with self.assertRaises(ValueError):
            self.funding(old="Active").before_update_after_submit()

    def test_funding_refund_blocks(self):
        with self.assertRaises(ValueError):
            self.funding(balance=12).before_update_after_submit()

    def test_funding_overdue_report_blocks(self):
        with self.assertRaises(ValueError):
            self.funding(reports=[Record(name="R",status="Planned",due_date="2026-01-01")]).before_update_after_submit()

    def test_funding_submitted_report_passes(self):
        doc=self.funding(reports=[Record(name="R",status="Submitted",due_date="2026-01-01")])
        doc.before_update_after_submit()
        self.assertEqual(doc.closeout_completed,1)

    def test_funding_schedule_no_new_rows_after_submit(self):
        doc=self.funding(reports=[Record(name="R",status="Submitted",due_date="2026-01-01")])
        doc.get_doc_before_save=lambda: Record(status="Closing",closeout_completed=0, reporting_schedule=[])
        with self.assertRaises(ValueError):
            doc.before_update_after_submit()

    def test_funding_allow_on_submit_metadata(self):
        for dt,fields in [("funding_agreement",["status","closeout_completed","reporting_schedule"]),("funding_reporting_schedule",["status","submitted_on","reference"])]:
            d=json.loads((APP/f"doctype/{dt}/{dt}.json").read_text())
            rows={f["fieldname"]:f for f in d["fields"]}
            for field in fields:
                self.assertEqual(rows[field]["allow_on_submit"],1)

    def test_managed_project_workflow_only_final_submits(self):
        recorder=Mock(return_value="updated")
        sys.modules[FOUNDATION+"workflow_manager"]=module(FOUNDATION+"workflow_manager",ensure_managed_workflow=recorder)
        self.frappe.clear_cache=Mock()
        self.frappe.db.get_value.return_value=0
        upgrade=load(FOUNDATION+"project_workflow_upgrade","enterprise_foundation/project_workflow_upgrade.py")
        spec={"Project Closure":{"states":["Draft","Approved","Closed","Cancelled"]},"Other":{"states":["Draft","Approved","Closed"]}}
        upgrade.upgrade_project_workflows(spec,(),Mock(),Mock(),lambda:{},lambda *args:[])
        first,second=[call.args[0] for call in recorder.call_args_list]
        self.assertEqual({s["state"]:s["doc_status"] for s in first["states"]},{"Draft":0,"Approved":0,"Closed":1,"Cancelled":2})
        self.assertTrue(all(s["doc_status"]==0 for s in second["states"]))

    def project_controller(self):
        financial=Mock()
        allocation=Mock()
        reconcile=Mock()
        sys.modules[FIN+"closeout"]=module(FIN+"closeout",validate_project_closeout=financial)
        sys.modules[SHARED+"closeout"]=module(SHARED+"closeout",validate_allocation_closeout=allocation)
        sys.modules[PM+"settings"]=module(PM+"settings",get_project_cycle_settings=Mock())
        sys.modules[PM+"services.readiness"]=module(PM+"services.readiness",assess=Mock())
        sys.modules[PM+"services.common"]=module(PM+"services.common",average_ratings=Mock(),validate_dates=Mock(),validate_team_employee=Mock(),unique_child_rows=Mock())
        sys.modules[PM+"services.project_reconciliation"]=module(PM+"services.project_reconciliation",reconcile_project=reconcile,reconcile_document_projects=Mock(),reconcile_deleted_document=Mock())
        controller=load(BASE+"doctype.project_closure.project_closure","doctype/project_closure/project_closure.py")
        doc=controller.ProjectClosure()
        doc.project="P"; doc.name="C"; doc.actual_closure_date=None
        doc._readiness=lambda:None
        doc.overall_closure_status="Ready for Closure"
        doc.lessons_learned="learned"; doc.sustainability_plan="plan"
        self.frappe.db.exists.return_value=False
        return doc,financial,allocation,reconcile

    def test_controller_sets_persistent_values_before_submit(self):
        doc,financial,allocation,reconcile=self.project_controller()
        doc.before_submit()
        financial.assert_called_once_with(doc,final=True)
        allocation.assert_called_once_with(doc,final=True)
        self.assertEqual(doc.project_closed,1)
        self.assertEqual(doc.status,"Approved")
        self.assertEqual(doc.actual_closure_date,"2026-06-15")
        reconcile.assert_not_called()
        doc.on_submit()
        reconcile.assert_called_once_with("P")

    def test_controller_failure_has_no_completion_side_effect(self):
        doc,financial,allocation,reconcile=self.project_controller()
        financial.side_effect=ValueError("blocked")
        with self.assertRaises(ValueError):
            doc.before_submit()
        self.assertFalse(hasattr(doc,"project_closed"))
        reconcile.assert_not_called()
        self.frappe.db.set_value.assert_not_called()

    def test_second_submitted_closure_rejected(self):
        doc,*_=self.project_controller()
        self.frappe.db.exists.return_value=True
        with self.assertRaises(ValueError):
            doc.before_submit()

    def test_cancel_reopens_only_affected_project(self):
        doc,*_=self.project_controller()
        doc.db_set=Mock()
        self.frappe.db.get_value.return_value="Completed"
        doc.on_cancel()
        doc.db_set.assert_called_once_with({"project_closed":0,"status":"Cancelled"},update_modified=False)
        self.frappe.db.set_value.assert_called_once_with("Project","P","status","Open",update_modified=False)

    def test_cancel_keeps_project_with_another_submitted_closure(self):
        doc,*_=self.project_controller()
        doc.db_set=Mock()
        self.frappe.db.exists.return_value=True
        doc.on_cancel()
        self.frappe.db.set_value.assert_not_called()

    def test_closure_existing_system_manager_permissions(self):
        data=json.loads((APP/"doctype/project_closure/project_closure.json").read_text())
        role=next(r for r in data["permissions"] if r["role"]=="System Manager")
        self.assertEqual([role.get(p) for p in ("submit","cancel","amend")],[1,1,1])

    def test_readiness_final_progress_and_optional_beneficiaries(self):
        config=Record(require_beneficiary_finalization=0,require_final_progress_update=1,warn_about_open_tasks_during_closure=0,block_closure_when_open_tasks_exist=0)
        sys.modules[PM+"settings"]=module(PM+"settings",get_project_cycle_settings=lambda:config)
        self.frappe.db.exists.return_value=False
        readiness=load(PM+"services.readiness","project_management/services/readiness.py")
        self.assertFalse(readiness.assess("P")["ready"])
        self.frappe.get_all.return_value=[Record(workflow_state="Approved",docstatus=0)]
        self.assertFalse(readiness.assess("P")["ready"])
        self.frappe.db.exists.side_effect=lambda dt, filters: dt == "Project Progress Update" and filters.get("status") == "Approved"
        self.assertTrue(readiness.assess("P")["ready"])

    def test_task_block_works_even_when_warning_switch_off(self):
        config=Record(require_beneficiary_finalization=0,require_final_progress_update=0,warn_about_open_tasks_during_closure=0,block_closure_when_open_tasks_exist=1)
        sys.modules[PM+"settings"]=module(PM+"settings",get_project_cycle_settings=lambda:config)
        self.frappe.db.count.side_effect=lambda dt,*a: 1 if dt=="Task" else 0
        readiness=load(PM+"services.readiness","project_management/services/readiness.py")
        self.assertFalse(readiness.assess("P")["ready"])


if __name__ == "__main__":
    unittest.main()
