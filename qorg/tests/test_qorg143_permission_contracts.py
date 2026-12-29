"""Native v16 permission hook contract and configuration-scoping regressions."""
import ast
import runpy
import sys
from pathlib import Path
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_remediation import ROOT, Record, load
from qorg.tests.test_qorg143_security_remediation import Base, Doc, mod


class PermissionContracts(Base):
    def test_every_registered_hook_accepts_native_ptype(self):
        hooks=runpy.run_path(str(ROOT/"hooks.py"))["has_permission"]
        for doctype, refs in hooks.items():
            for ref in ([refs] if isinstance(refs,str) else refs):
                *parts,name=ref.split(".")
                path=ROOT.parent.joinpath(*parts).with_suffix(".py")
                node=next(n for n in ast.parse(path.read_text()).body if isinstance(n,ast.FunctionDef) and n.name==name)
                self.assertIn("ptype",[a.arg for a in node.args.args+node.args.kwonlyargs],(doctype,ref))

    def test_managed_state_v16_does_not_treat_write_as_read(self):
        m=load("qorg.qorg.enterprise_foundation.permissions","enterprise_foundation/permissions.py")
        self.f.get_roles.return_value=["System Manager"]
        self.assertTrue(m.managed_state_has_permission(user="alice",ptype="read"))
        self.assertFalse(m.managed_state_has_permission(user="alice",ptype="write"))
        self.assertFalse(m.managed_state_has_permission(user="alice",ptype="delete"))

    def test_employee_confidential_contract_is_read_only(self):
        m=load("qorg.qorg.unified_contracts.permissions","unified_contracts/permissions.py")
        self.f.db.get_value.return_value="E1"
        doc=Doc(qorg_confidential=1,party_type="Employee",party_name="E1")
        self.assertTrue(m.contract_has_permission(doc,ptype="read"))
        self.assertFalse(m.contract_has_permission(doc,ptype="write"))

    def test_missing_employee_does_not_match_unassigned_evaluation(self):
        m=load("qorg.qorg.employee_lifecycle.perf_perm","employee_lifecycle/perf_perm.py")
        self.f.db.get_value.return_value=None
        self.assertFalse(m.assignment_has_permission(Doc(reviewer=None,employee=None,status="Draft"),ptype="read"))

    def test_training_request_authorization_uses_previous_state_and_owner(self):
        m=load("qorg.qorg.employee_lifecycle.learning_permissions","employee_lifecycle/learning_permissions.py")
        self.f.db.get_value.return_value="E1"
        doc=Doc(doctype="Training Need Request",name="N1",requested_by="alice",status="Draft",participants=[])
        self.f.get_doc.return_value=Doc(requested_by="bob",status="Draft",participants=[],requested_for_employee="E2")
        self.assertFalse(m.training_need_has_permission(doc,ptype="write"))
        self.f.get_doc.return_value=Doc(requested_by="alice",status="Draft",participants=[])
        doc.status="Pending HR Review"
        self.assertTrue(m.training_need_has_permission(doc,ptype="write"))

    def test_project_export_is_read_and_not_write(self):
        m=load("qorg.qorg.project_management.permissions","project_management/permissions.py")
        m._projects=Mock(return_value=["P1"]);m._can_write=Mock(return_value=False)
        doc=Doc(project="P1",doctype="Project Result")
        self.assertTrue(m.project_result_has(doc,ptype="export"))
        self.assertFalse(m.project_result_has(doc,ptype="write"))

    def test_project_cannot_be_moved_into_own_scope_by_forging_payload(self):
        m=load("qorg.qorg.project_management.permissions","project_management/permissions.py")
        m._projects=Mock(return_value=["P1"]);m._can_write=Mock(return_value=True)
        self.f.get_doc.return_value=Doc(project="P2")
        self.assertFalse(m.project_result_has(Doc(name="R1",project="P1",doctype="Project Result"),ptype="write"))

    def test_accounts_user_can_edit_only_scoped_budget_line(self):
        m=load("qorg.qorg.finance_budget_grants.permissions","finance_budget_grants/permissions.py")
        self.f.get_roles.return_value=["Accounts User"]
        m._values=Mock(side_effect=lambda user,doctype,target: {"C1"} if doctype=="Company" else {"P1"})
        doc=Doc(("company","project"),name="L1",doctype="Budget Line",company="C1",project="P1")
        self.f.db.get_value.return_value=Record(company="C1",project="P1")
        self.assertTrue(m.finance_document_permission(doc,ptype="write"))
        self.f.db.get_value.return_value=Record(company="C2",project="P2")
        self.assertFalse(m.finance_document_permission(doc,ptype="write"))
        m._values.side_effect=None;m._values.return_value=set()
        self.assertFalse(m.finance_document_permission(doc,ptype="write"))

    def test_task_disabled_restores_native_permission_checks(self):
        m=self.task_module(enabled=0)
        self.assertEqual(m.task_query_condition(),"")
        self.assertTrue(m.has_task_permission(Doc(name="T1"),ptype="write"))
        self.f.db.get_value.assert_not_called()

    def test_task_supervisor_read_not_write_and_forged_owner_not_authorized(self):
        m=self.task_module(enabled=1)
        self.f.db.get_value.return_value=Record(owner="bob",custom_user_id="bob",custom_assign_to="E2")
        self.f.db.exists.return_value=False
        doc=Doc(name="T1",owner="alice",custom_user_id="alice",custom_assign_to="E1")
        self.assertTrue(m.has_task_permission(doc,ptype="read"))
        self.assertFalse(m.has_task_permission(doc,ptype="write"))

    def task_module(self,enabled):
        ns="qorg.qorg.task_management."
        deps={ns+"scope":mod(ns+"scope",can_manage_employee=Mock(return_value=False),
                            descendants=Mock(return_value=["E1","E2"]),employee_for_user=Mock(return_value="E1")),
              ns+"settings":mod(ns+"settings",get_settings=Mock(return_value=Record(enabled=enabled,administrative_role="Task Management Administrator"))),
              ns+"services":mod(ns+"services",request_status=Mock(return_value="Draft"))}
        with patch.dict(sys.modules,deps):
            return load(ns+"permissions","task_management/permissions.py")


class CompanySettingsLinks(Base):
    def setUp(self):
        super().setUp()
        self.m=load("qorg.qorg.enterprise_foundation.company_settings_links","enterprise_foundation/company_settings_links.py")
        self.docs={"payroll_allocation_clearing_account":"Account","payroll_account_group":"Account",
                   "shared_cost_default_cost_center":"Cost Center","default_procurement_policy":"Procurement Policy Rule"}
        self.doc=Doc(tuple(self.docs),company="C1",payroll_allocation_clearing_account="A1",
                     payroll_account_group="G1",shared_cost_default_cost_center="CC1",default_procurement_policy="POL1")
        self.doc.meta.get_field=lambda field:Record(options=self.docs[field],label=field)
        self.f.get_meta.return_value=Record(has_field=lambda f:f in ("company","is_group"))
        self.values={"A1":Record(company="C1",is_group=0),"G1":Record(company="C1",is_group=1),
                     "CC1":Record(company="C1",is_group=0),"POL1":Record(company=None)}
        self.f.db.get_value.side_effect=lambda dt,name,*a,**kw:self.values.get(name)

    def test_valid_posting_accounts_and_global_policy(self):
        self.assertEqual(self.m.invalid_company_links(self.doc),[])

    def test_cross_company_account_reported(self):
        self.values["A1"]["company"]="C2"
        self.assertEqual(self.m.invalid_company_links(self.doc)[0]["reason"],"Different Company")

    def test_group_not_postable_and_payroll_group_must_be_group(self):
        self.values["A1"]["is_group"]=1;self.values["G1"]["is_group"]=0
        self.assertEqual({i["reason"] for i in self.m.invalid_company_links(self.doc)},{"Group Required","Non-group Required"})

    def test_missing_reference_reported(self):
        del self.values["CC1"]
        self.assertEqual(self.m.invalid_company_links(self.doc)[0]["reason"],"Missing Reference")
