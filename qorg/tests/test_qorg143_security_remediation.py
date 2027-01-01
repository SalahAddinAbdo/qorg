"""Batch 4 branch-level regression checks; no Frappe site is accessed."""
import json
import runpy
import sys
import unittest
from contextlib import nullcontext
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_remediation import ROOT, Record, fake_frappe, load


class Denied(Exception):
    pass


def throw(message, exc=Denied):
    raise exc(message)


def mod(name, **attrs):
    m = ModuleType(name)
    m.__dict__.update(attrs)
    return m


def install_native_scope_mock(test, rows):
    native = mod("frappe.permissions", get_user_permissions=lambda user: rows(),
                 get_allowed_docs_for_doctype=lambda entries, dt: [r.doc for r in entries if not r.applicable_for or r.applicable_for == dt])
    p = patch.dict(sys.modules, {"frappe.permissions": native})
    p.start()
    test.addCleanup(p.stop)


class Doc(Record):
    def __init__(self, fields=(), **kwargs):
        super().__init__(**kwargs)
        self.meta = SimpleNamespace(has_field=lambda field: field in fields)
        self.flags = SimpleNamespace()
        self.is_new = Mock(return_value=False)
        self.check_permission = Mock()

    def __getattr__(self, name):
        return self.get(name)

    def __setattr__(self, name, value):
        self[name] = value

    def set(self, field, value):
        self[field] = value


class Base(unittest.TestCase):
    def setUp(self):
        f, u = fake_frappe()
        f._ = lambda s: s
        f.throw = throw
        f.PermissionError = Denied
        f.whitelist = lambda **kw: lambda func: func
        f.session = SimpleNamespace(user="alice")
        f.flags = SimpleNamespace()
        f.get_roles = Mock(return_value=[])
        f.get_doc = Mock()
        f.get_meta = Mock()
        f.get_all = Mock(return_value=[])
        f.bold = str
        f.db.exists.return_value = True
        u.now_datetime = lambda: "2026-12-26"
        u.get_datetime = lambda value: value
        u.date_diff = Mock()
        self.f, self.u = f, u
        self.p = patch.dict(sys.modules, {"frappe": f, "frappe.utils": u})
        self.p.start()
        self.addCleanup(self.p.stop)


class ResponsibilityTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load("qorg.qorg.workflow.permissions", "workflow/permissions.py")
        self.current = self.m.RESPONSIBLE_FIELD
        self.previous = self.m.PREVIOUS_FIELD
        self.doc = Doc((self.current, self.previous), doctype="Request", name="R1",
                       **{self.current:"alice", self.previous:"bob"})
        self.f.db.get_value.return_value = {self.current:"alice", self.previous:"bob"}

    def test_assignee_can_edit_unmodified_assignment(self):
        self.m.validate_responsible_user(self.doc)

    def test_assignee_cannot_forge_next_user(self):
        self.doc[self.current] = "mallory"
        with self.assertRaises(Denied):
            self.m.validate_responsible_user(self.doc)

    def test_assignee_cannot_forge_previous_user(self):
        self.doc[self.previous] = "mallory"
        with self.assertRaises(Denied):
            self.m.validate_responsible_user(self.doc)

    def test_unassigned_cannot_self_assign(self):
        self.f.db.get_value.return_value = {}
        with self.assertRaises(Denied):
            self.m.validate_responsible_user(self.doc)

    def test_non_assignee_cannot_cancel(self):
        self.f.session.user = "other"
        with self.assertRaises(Denied):
            self.m.validate_responsible_user(self.doc, "before_cancel")

    def test_admin_can_edit_but_not_forge_fields(self):
        self.f.session.user = "Administrator"
        self.m.validate_responsible_user(self.doc)
        self.doc[self.previous] = "mallory"
        with self.assertRaises(Denied):
            self.m.validate_responsible_user(self.doc)

    def test_atomic_marker_allows_validated_change(self):
        self.doc.flags.qorg_atomic_workflow_handoff = True
        self.doc[self.current] = "bob"
        self.m.validate_responsible_user(self.doc)

    def test_import_new_clears_both_fields(self):
        self.f.db.get_value.return_value = None
        self.doc.is_new.return_value = True
        self.m.validate_responsible_user(self.doc)
        self.assertIsNone(self.doc[self.current])
        self.assertIsNone(self.doc[self.previous])

    def test_initial_workflow_draft_uses_session_not_client_assignment(self):
        self.doc.is_new.return_value = True
        self.doc.docstatus = 0
        self.doc.workflow_state = "Draft"
        self.doc.owner = "other"
        self.f.db.get_value.return_value = "Flow"
        self.f.get_cached_doc.return_value = Record(workflow_state_field="workflow_state",
            states=[Record(state="Draft", doc_status="0")],
            transitions=[Record(state="Draft", next_state="Review")])
        self.m.validate_responsible_user(self.doc)
        self.assertEqual(self.doc[self.current], "alice")
        self.assertIsNone(self.doc[self.previous])

    def test_new_record_in_noninitial_state_does_not_acquire_responsibility(self):
        self.doc.is_new.return_value = True
        self.doc.docstatus = 0
        self.doc.workflow_state = "Review"
        self.f.db.get_value.return_value = "Flow"
        self.f.get_cached_doc.return_value = Record(workflow_state_field="workflow_state",
            states=[Record(state="Draft", doc_status="0")],
            transitions=[Record(state="Draft", next_state="Review")])
        self.m.validate_responsible_user(self.doc)
        self.assertIsNone(self.doc[self.current])

    def test_server_resolved_initial_supervisor_retained(self):
        self.doc.is_new.return_value = True
        self.doc.employee = "E1"
        self.f.db.get_value.side_effect = ["E2", "supervisor", 1]
        route = load("qorg.qorg.employee_mobility.routing", "employee_mobility/routing.py")
        route.set_initial_responsibility(self.doc)
        self.m.validate_responsible_user(self.doc)
        self.assertEqual(self.doc[self.current], "supervisor")
        self.assertIsNone(self.doc[self.previous])

    def test_hooks_preserve_all_guards(self):
        hooks = runpy.run_path(str(ROOT / "hooks.py"))
        for event in ("before_cancel", "before_update_after_submit", "on_trash"):
            handlers = hooks["doc_events"]["*"][event]
            self.assertIn("qorg.qorg.workflow.permissions.validate_responsible_user", handlers)
            self.assertIn("qorg.qorg.enterprise_foundation.policy_enforcement.enforce_model_policy", handlers)


class TransitionTests(Base):
    def setUp(self):
        super().setUp()
        self.perm = load("qorg.qorg.workflow.permissions", "workflow/permissions.py")
        class Status(int):
            def is_draft(self): return self == 0
            def is_submitted(self): return self == 1
            def is_cancelled(self): return self == 2
        self.Status = Status
        sys.modules["frappe.model.docstatus"] = mod("frappe.model.docstatus", DocStatus=Status)
        state = Record(state="Approved",doc_status=1,update_field=None)
        workflow = Record(workflow_state_field="workflow_state",states=[state])
        sys.modules["frappe.model.workflow"] = mod("frappe.model.workflow",WorkflowTransitionError=Denied,
            get_transitions=lambda doc: [],get_workflow=lambda dt: workflow,has_approval_access=lambda *a:True)
        sys.modules["qorg.qorg.api.signatures"] = mod("qorg.qorg.api.signatures",apply_signature_values=Mock())
        self.m = load("qorg.qorg.workflow.actions","workflow/actions.py")
        self.doc = Doc((self.perm.RESPONSIBLE_FIELD,self.perm.PREVIOUS_FIELD),doctype="Request",name="R1",docstatus=Status(0))
        self.doc.submit=Mock()
        self.doc.add_comment=Mock()
        self.m._run_transition_tasks=Mock()
        self.transition=Record(next_state="Approved")

    def test_submit_checks_native_permissions_before_tasks(self):
        self.doc.check_permission.side_effect=lambda right: throw("Denied") if right=="submit" else None
        with self.assertRaises(Denied):
            self.m._apply_workflow_transition(self.doc,self.transition)
        self.m._run_transition_tasks.assert_not_called()
        self.doc.submit.assert_not_called()

    def test_legal_submit_preserves_native_operation(self):
        self.m._apply_workflow_transition(self.doc,self.transition)
        self.doc.check_permission.assert_any_call("write")
        self.doc.check_permission.assert_any_call("submit")
        self.doc.submit.assert_called_once()
        self.assertEqual(self.doc.workflow_state,"Approved")

    def test_cancel_requires_native_cancel_permission(self):
        self.doc.docstatus=self.Status(1)
        self.m._check_transition_permission(self.doc,self.Status(2))
        self.doc.check_permission.assert_called_once_with("cancel")

    def test_invalid_status_rejected_before_tasks(self):
        with self.assertRaises(Denied):
            self.m._check_transition_permission(self.doc,self.Status(2))
        self.doc.check_permission.assert_not_called()

    def test_handoff_tracks_previous_actual_assignee(self):
        self.doc[self.perm.RESPONSIBLE_FIELD]="prior"
        self.m._validate_next_user=Mock()
        self.m._prepare_assignment(self.doc,Record(custom_responsibility_routing=self.m.ROUTING_SELECT),"next")
        self.assertEqual(self.doc[self.perm.PREVIOUS_FIELD],"prior")
        self.assertEqual(self.doc[self.perm.RESPONSIBLE_FIELD],"next")

    def test_handoff_denies_target_without_read_permission(self):
        self.m._validate_next_user=Mock()
        self.f.has_permission.return_value=False
        with self.assertRaises(Denied):
            self.m._prepare_assignment(self.doc,Record(custom_responsibility_routing=self.m.ROUTING_SELECT),"next")

    def test_next_stage_cannot_be_assigned_to_creator_when_self_approval_disabled(self):
        self.doc.owner = "alice"
        self.f.get_roles.return_value = ["Reviewer"]
        self.m.get_workflow = Mock(return_value=Record(
            states=[Record(state="Review", doc_status=0), Record(state="Approved", doc_status=1)],
            transitions=[Record(state="Review", next_state="Approved",
                                allowed="Reviewer", allow_self_approval=0)]))
        self.m.has_approval_access = lambda user, doc, row: user != doc.owner or row.allow_self_approval
        self.m._validate_next_user = Mock()
        transition = Record(next_state="Review", custom_responsibility_routing=self.m.ROUTING_SELECT)
        with self.assertRaisesRegex(Denied, "self approval is not allowed"):
            self.m._prepare_assignment(self.doc, transition, "alice")
        self.assertIsNone(self.doc.get(self.perm.RESPONSIBLE_FIELD))
        self.m._prepare_assignment(self.doc, transition, "other")
        self.assertEqual(self.doc[self.perm.RESPONSIBLE_FIELD], "other")

    def test_next_stage_allows_creator_for_configured_self_action(self):
        self.doc.owner = "alice"
        self.f.get_roles.return_value = ["Stock User"]
        self.m.get_workflow = Mock(return_value=Record(
            states=[Record(state="Counting", doc_status=0), Record(state="Review", doc_status=0)],
            transitions=[Record(state="Counting", next_state="Review",
                                allowed="Stock User", allow_self_approval=1)]))
        self.m.has_approval_access = lambda user, doc, row: user != doc.owner or row.allow_self_approval
        self.m._validate_next_user = Mock()
        self.m._prepare_assignment(self.doc, Record(next_state="Counting",
            custom_responsibility_routing=self.m.ROUTING_SELECT), "alice")
        self.assertEqual(self.doc[self.perm.RESPONSIBLE_FIELD], "alice")

    def test_next_stage_rejects_user_without_action_role(self):
        self.f.get_roles.return_value = ["Unrelated"]
        self.m.get_workflow = Mock(return_value=Record(
            states=[Record(state="Review", doc_status=0), Record(state="Approved", doc_status=1)],
            transitions=[Record(state="Review", next_state="Approved", allowed="Reviewer")]))
        self.m._validate_next_user = Mock()
        with self.assertRaisesRegex(Denied, "no role permitted"):
            self.m._prepare_assignment(self.doc, Record(next_state="Review",
                custom_responsibility_routing=self.m.ROUTING_SELECT), "other")


class PolicyTests(Base):
    def setUp(self):
        super().setUp()
        self.f.session.user = "Administrator"
        sys.modules["frappe.permissions"] = mod("frappe.permissions", get_rights=lambda dt: [])
        state = "qorg.qorg.doctype.managed_configuration_state.managed_configuration_state"
        sys.modules[state] = mod(state, managed_state_write=nullcontext)
        self.m = load("qorg.qorg.enterprise_foundation.model_policy_engine", "enterprise_foundation/model_policy_engine.py")
        self.rows = [{"role": "Officer", "permlevel": 0, "if_owner": 0, "read": 1, "write": 1, "print": 0, "email": 0},
                     {"role":"Manager","permlevel":0,"if_owner":0,"read":1,"print":1,"email":1}]

    def test_read_only_never_escalates_print_email(self):
        rows = self.m._policy_rows(self.rows, "Read Only", 1, 1)
        self.assertEqual((rows[0]["print"], rows[0]["email"], rows[0]["write"]), (0, 0, 0))
        self.assertEqual((rows[1]["print"], rows[1]["email"]), (1, 1))
        self.assertEqual(self.rows[0]["write"], 1)

    def test_read_only_can_revoke_existing_rights(self):
        row = self.m._policy_rows(self.rows, "Read Only", 0, 0)[1]
        self.assertEqual((row["print"], row["email"]), (0, 0))

    def test_restricted_removes_native_rights(self):
        for row in self.m._policy_rows(self.rows, "Restricted"):
            self.assertFalse(any(row.get(k) for k in self.m.ALL_RIGHTS))

    def test_drift_prevents_permission_overwrite(self):
        applied = {"source":"Custom DocPerm","rows":self.m._policy_rows(self.rows,"Read Only")}
        self.m._snapshot = Mock(return_value={"source":"Custom DocPerm","rows":self.rows})
        with self.assertRaises(Denied):
            self.m._assert_not_drifted("Request", {"applied_permissions":applied})
        self.f.db.delete.assert_not_called()

    def test_legacy_exact_permissions_accepted(self):
        legacy = {"source":"Custom DocPerm","rows":self.m._policy_rows(self.rows,"Read Only",1,0,legacy=True)}
        self.m._snapshot = Mock(return_value=legacy)
        self.m._assert_not_drifted("Request", {"snapshot":{"source":"DocPerm","rows":self.rows},"policy":"Read Only"})

    def test_legacy_drift_refused(self):
        self.m._snapshot = Mock(return_value={"source":"Custom DocPerm","rows":self.rows})
        with self.assertRaises(Denied):
            self.m._assert_not_drifted("Request", {"snapshot":{"source":"DocPerm","rows":self.rows},"policy":"Read Only"})

    def test_non_admin_cannot_apply_action_policy(self):
        self.f.session.user = "alice"
        with self.assertRaises(Denied):
            self.m.apply_action_policy("Request","Standard")

    def test_unknown_policy_fails_before_any_write(self):
        self.m._validate_target = Mock()
        with self.assertRaises(Denied):
            self.m.apply_model_policy("Request","Typo")
        self.f.db.delete.assert_not_called()


class ProcurementTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load("qorg.qorg.procurement_contracting.actions", "procurement_contracting/actions.py")
        self.process = Doc(name="P1", status="Opening Completed")
        self.sub = Doc(name="SUB1", procurement_process="P1", supplier="SUP1", docstatus=1, submission_status="Submitted")
        self.f.get_doc.side_effect = lambda dt, n: self.process if dt == "Procurement Process" else self.sub
        self.f.get_meta.return_value = SimpleNamespace(has_field=lambda f: f == "supplier")
        self.f.db.get_value.return_value = None

    def test_get_submitted_mr_does_not_run_validation(self):
        self.process.docstatus=1
        self.process.material_request_type="Purchase"
        self.process.run_method=Mock()
        self.f.get_doc.side_effect = None
        self.f.get_doc.return_value=self.process
        self.m._submitted_mr("MR1")
        self.process.run_method.assert_not_called()

    def test_stage_defaults_are_safe_and_do_not_insert_incomplete_doc(self):
        result = self.m.create_or_open_process_stage("P1", "Technical Evaluation", {"submission":"SUB1","supplier":"SUP1"})
        self.assertEqual(result, {"defaults":{"procurement_process":"P1","submission":"SUB1","supplier":"SUP1"}})
        self.assertEqual(self.f.get_doc.call_count, 2)

    def test_stage_rejects_forged_process_field(self):
        with self.assertRaises(Denied):
            self.m.create_or_open_process_stage("P1","Technical Evaluation",{"submission":"SUB1","procurement_process":"P2"})

    def test_stage_rejects_foreign_submission(self):
        self.sub.procurement_process="P2"
        with self.assertRaises(Denied):
            self.m.create_or_open_process_stage("P1","Technical Evaluation",{"submission":"SUB1"})

    def test_stage_rejects_injected_supplier(self):
        with self.assertRaises(Denied):
            self.m.create_or_open_process_stage("P1","Technical Evaluation",{"submission":"SUB1","supplier":"SUP2"})

    def test_stage_rejects_draft_bid(self):
        self.sub.docstatus=0
        with self.assertRaises(Denied):
            self.m.create_or_open_process_stage("P1","Bid Precheck",{"submission":"SUB1"})

    def test_stage_rejects_withdrawn_bid(self):
        self.sub.submission_status="Withdrawn"
        with self.assertRaises(Denied):
            self.m.create_or_open_process_stage("P1","Bid Precheck",{"submission":"SUB1"})

    def test_existing_stage_requires_read_not_create(self):
        self.f.db.get_value.return_value="EV1"
        self.f.has_permission.return_value=False
        result=self.m.create_or_open_process_stage("P1","Bid Precheck",{"submission":"SUB1"})
        self.assertEqual(result,{"existing":"EV1"})
        self.sub.check_permission.assert_called_with("read")

    def test_existing_unreadable_stage_not_disclosed(self):
        self.f.db.get_value.return_value="EV1"
        target=Doc(name="EV1")
        target.check_permission.side_effect=Denied
        self.f.get_doc.side_effect=lambda dt,n: self.process if dt=="Procurement Process" else (self.sub if dt=="Procurement Submission" else target)
        with self.assertRaises(Denied):
            self.m.create_or_open_process_stage("P1","Bid Precheck",{"submission":"SUB1"})

    def test_contract_requires_submitted_award(self):
        self.sub.decision="Approved"
        self.sub.docstatus=0
        with self.assertRaises(Denied):
            self.m.create_or_open_contract("AW1")

    def test_contract_record_requires_procurement_link(self):
        self.sub.qorg_lifecycle_status="Active"
        with self.assertRaises(Denied):
            self.m.create_or_open_contract_record("C1","Commitment Ledger")


class FinanceScopeTests(Base):
    def setUp(self):
        super().setUp()
        self.m=load("qorg.qorg.finance_budget_grants.permissions","finance_budget_grants/permissions.py")
        self.f.get_roles.return_value=["Accounts User"]
        self.f.db.escape.side_effect=lambda s:repr(s)
        self.f.get_meta.return_value=SimpleNamespace(has_field=lambda f:f in ("project","company"))
        self.doc=Doc(("company","project"),doctype="Funding Agreement",company="A",project="P1")
        self.native_rows = {"Company": [Record(doc="A", applicable_for=None)], "Project": [Record(doc="P1", applicable_for=None)]}
        install_native_scope_mock(self, lambda: self.native_rows)

    def test_company_and_project_apply_to_list_and_document(self):
        self.assertTrue(self.m.funding_agreement_permission(self.doc,"alice","read"))
        query=self.m.funding_agreement_query("alice")
        self.assertIn("company",query);self.assertIn("project",query)
        self.doc.company="B"
        self.assertFalse(self.m.funding_agreement_permission(self.doc,"alice","read"))
        self.doc.company="A";self.doc.project="P2"
        self.assertFalse(self.m.funding_agreement_permission(self.doc,"alice","read"))

    def test_nonprivileged_cannot_write(self):
        self.assertFalse(self.m.funding_agreement_permission(self.doc,"alice","write"))

    def test_unscoped_nonprivileged_cannot_read_direct(self):
        self.native_rows = {}
        self.assertEqual(self.m.funding_agreement_query("alice"),"1=0")
        self.assertFalse(self.m.funding_agreement_permission(self.doc,"alice","read"))

    def test_other_doctype_user_permission_not_applied(self):
        self.native_rows = {"Company": [Record(doc="B", applicable_for="Other")]}
        self.assertEqual(self.m._values("alice","Company","Funding Agreement"),set())

    def test_ledger_procurement_role_native_access_preserved(self):
        self.f.get_roles.return_value=["Procurement Officer"]
        self.doc.doctype="Commitment Ledger"
        self.assertTrue(self.m.finance_document_permission(self.doc,"alice","write"))

    def test_project_closure_query_uses_project_team(self):
        hooks=runpy.run_path(str(ROOT/"hooks.py"))
        self.assertEqual(hooks["permission_query_conditions"]["Project Closure"],
                         "qorg.qorg.project_management.permissions.project_closure_query")
        self.assertNotIn("Commitment Entry",hooks["has_permission"])


class ManagedWorkflowTests(Base):
    def setUp(self):
        super().setUp()
        state = "qorg.qorg.doctype.managed_configuration_state.managed_configuration_state"
        sys.modules[state] = mod(state, managed_state_write=nullcontext)
        self.m = load("qorg.qorg.enterprise_foundation.workflow_manager","enterprise_foundation/workflow_manager.py")
        self.definition={"workflow_name":"W","document_type":"Request","is_active":1,
                         "workflow_state_field":"status","send_email_alert":0,
                         "states":[{"state":"Draft","doc_status":0,"allow_edit":"Manager"}],
                         "transitions":[{"state":"Draft","next_state":"Approved","action":"Approve","allowed":"Manager","allow_self_approval":0}]}
        self.current=Mock()
        modified=json.loads(json.dumps(self.definition))
        modified["transitions"][0]["custom_target_role"]="Director"
        self.current.as_dict.return_value=modified
        self.state=SimpleNamespace(applied_fingerprint=self.m.workflow_fingerprint(self.definition),
                                   management_status="Managed",save=Mock())
        self.f.db.exists.return_value="Workflow::W"
        self.f.db.get_value.side_effect=lambda dt,filters,*a: None if filters.get("is_active") else "W"
        self.f.get_doc.side_effect=lambda dt,name:self.state if dt=="Managed Configuration State" else self.current

    def test_custom_routing_changes_fingerprint(self):
        self.assertNotEqual(self.m.workflow_fingerprint(self.definition),self.m.workflow_fingerprint(self.current))

    def test_repeated_migration_does_not_adopt_administrator_workflow(self):
        original=self.state.applied_fingerprint
        for _ in range(2):
            self.assertEqual(self.m.ensure_managed_workflow(self.definition,"2"),"preserved")
        self.assertEqual(self.state.applied_fingerprint,original)
        self.assertEqual(self.state.management_status,"Administrator Modified")
        self.current.save.assert_not_called()

    def test_old_corrupted_adopted_fingerprint_remains_preserved(self):
        self.state.management_status="Administrator Modified"
        self.state.applied_fingerprint=self.m.workflow_fingerprint(self.current)
        self.assertEqual(self.m.ensure_managed_workflow(self.definition,"2"),"preserved")
        self.current.save.assert_not_called()

    def test_competing_active_workflow_is_not_replaced(self):
        self.f.db.get_value.side_effect=lambda dt,filters,*a:"External Workflow" if filters.get("is_active") else "W"
        self.assertEqual(self.m.ensure_managed_workflow(self.definition,"2"),"preserved")
        self.assertEqual(self.state.management_status,"Conflict")
        self.current.save.assert_not_called()


class FreezeTests(Base):
    def setUp(self):
        super().setUp()
        self.m=load("qorg.qorg.procurement_contracting.process_engine","procurement_contracting/process_engine.py")
        self.doc=Doc(doctype="Procurement Process",name="P1",status="Draft Setup",setup_frozen=0,
                     policy_rule="R",procurement_method="M",procurement_type="Goods",
                     criteria=[],technical_weight=0,financial_weight=0,technical_threshold=0,two_envelope=0)
        self.old=Doc(**{k:v for k,v in self.doc.items() if k not in ("meta","flags","is_new","check_permission")})
        self.doc.get_doc_before_save=Mock(return_value=self.old)

    def test_draft_snapshot_is_not_client_supplied(self):
        self.doc.is_new.return_value=True
        self.doc.policy_snapshot="forged"
        self.doc.setup_frozen=1
        self.m.assert_not_frozen(self.doc)
        self.assertIsNone(self.doc.policy_snapshot)
        self.assertEqual(self.doc.setup_frozen,0)

    def test_approval_freezes_setup(self):
        self.doc.status="Setup Approved"
        self.m.freeze_approved_setup(self.doc)
        self.assertEqual(self.doc.setup_frozen,1)
        self.assertEqual(len(self.doc.frozen_hash),64)

    def test_unsetting_frozen_flag_is_rejected(self):
        self.old.setup_frozen=1
        self.doc.setup_frozen=0
        with self.assertRaises(Denied):
            self.m.assert_not_frozen(self.doc)

    def test_changing_frozen_method_is_rejected(self):
        self.old.setup_frozen=self.doc.setup_frozen=1
        self.doc.procurement_method="Other"
        with self.assertRaises(Denied):
            self.m.assert_not_frozen(self.doc)


class ClearanceTests(Base):
    def setUp(self):
        super().setUp()
        self.m=load("qorg.qorg.employee_lifecycle.separation_clearance.services","employee_lifecycle/separation_clearance/services.py")

    def test_arbitrary_doctype_not_accepted(self):
        with self.assertRaises(Denied):
            self.m._clearance_doc("Employee","E1")
        self.f.get_doc.assert_not_called()

    def test_hr_user_cannot_administer_user_access(self):
        self.f.get_roles.return_value=["HR User"]
        with self.assertRaises(Denied):
            self.m._access_manager()
        self.f.db.set_value.assert_not_called()

    def test_system_manager_authorized(self):
        self.f.get_roles.return_value=["System Manager"]
        self.m._access_manager()


if __name__ == "__main__":
    unittest.main()
