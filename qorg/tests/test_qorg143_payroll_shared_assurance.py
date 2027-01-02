"""Source-level regression checks for shared allocation and payroll lifecycle."""
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod
from qorg.tests.test_qorg143_remediation import load

S = "qorg.qorg.shared_cost_allocation."
P = "qorg.qorg.payroll_workforce_allocation."
F = "qorg.qorg.finance_budget_grants."


class SharedAllocationTests(Base):
    def setUp(self):
        super().setUp()
        self.u.flt=lambda value,precision=None: round(float(value or 0),precision) if precision is not None else float(value or 0)
        self.u.add_days=Mock();self.u.add_months=Mock();self.u.nowdate=lambda:"2026-12-27"
        self.balance=Mock(return_value={"available":100})
        self.pending=Mock(return_value=0)
        self.f.new_doc=Mock()
        self.patch=patch.dict(sys.modules,{
            S+"validation":mod(S+"validation",validate_rule=Mock()),
            S+"forecast":mod(S+"forecast",pending_shared_cost=self.pending),
            "qorg.qorg.enterprise_foundation.effective_settings":mod("settings",get_company_effective_setting=Mock()),
            P+"eligibility":mod(P+"eligibility",available_budget=self.balance),
            P+"dimensions":mod(P+"dimensions",active_dimensions=lambda:[],resolve_dimensions=Mock()),
        })
        self.patch.start();self.addCleanup(self.patch.stop)
        self.e=load(S+"engine","shared_cost_allocation/engine.py")

    def test_rounding_does_not_distribute_excluded_amount(self):
        rule=Doc(difference_handling="Allocate Rounding Difference",allow_partial_allocation=1)
        self.assertEqual(self.e._rounded_parts([20,0,10],rule,100),[20,0,10])
        doc=Doc()
        self.e._finish(doc,rule,100,30)
        self.assertEqual(doc.unallocated_amount,70)
        self.assertEqual(doc.rounding_difference,0)

    def test_rounding_conserves_source(self):
        rule=Doc(difference_handling="Allocate Rounding Difference")
        amounts=self.e._rounded_parts([1/3]*3,rule,1)
        self.assertAlmostEqual(sum(amounts),1)
        self.assertAlmostEqual(sum(self.e._rounded_parts([0.005,0.005],rule,0.01)),0.01)

    def test_partial_disallowed_on_substantive_difference(self):
        with self.assertRaises(Denied):
            self.e._finish(Doc(),Doc(allow_partial_allocation=0,difference_handling="Allocate Rounding Difference"),100,30)

    def test_aggregate_budget_checks_use_company_amount_and_actual_period(self):
        doc=Doc(posting_date="2026-12-27",entries=[Doc(budget_line="B",allocated_amount=60),Doc(budget_line="B",allocated_amount=50)])
        with self.assertRaises(Denied):
            self.e._check_budget(doc,Doc(allow_budget_override=0),lock=True)
        self.assertEqual(doc.entries[1].budget_available_before,40)
        self.assertEqual(doc.entries[1].budget_available_after,-10)
        self.balance.assert_called_once_with("B",posting_date="2026-12-27",reference_doctype="Journal Entry",transaction_type="Actual",exclude_shared_run=doc.name)
        self.e._check_budget(doc,Doc(allow_budget_override=1))
        self.assertEqual(doc.over_budget_entries,1)

    def test_other_approved_shared_runs_reduce_available_budget(self):
        self.balance.return_value={"available":60,"pending_shared_costs":40}
        doc=Doc(name="CURRENT",posting_date="2026-12-27",entries=[Doc(budget_line="B",allocated_amount=65)])
        with self.assertRaises(Denied):
            self.e._check_budget(doc,Doc(company="C",allow_budget_override=0))
        self.balance.assert_called_once_with("B",posting_date="2026-12-27",reference_doctype="Journal Entry",transaction_type="Actual",exclude_shared_run="CURRENT")
        self.pending.assert_not_called()
        self.assertEqual(doc.entries[0].budget_available_before,60)

    def test_total_recovery_cap_includes_predecessor_and_pending_positive(self):
        predecessor=Doc(name="OLD",company="C",allocation_category="Indirect Cost Recovery")
        rule=Doc(name="NEW",company="C",allocation_category="Indirect Cost Recovery",
                 total_recovery_cap=100,supersedes_rule="OLD")
        self.f.get_doc.return_value=predecessor
        self.f.get_all.return_value=[
            Doc(allocated_amount=50,run_status="Posted",journal_entry="J1"),
            Doc(allocated_amount=20,run_status="Journal Draft Created",journal_entry="D1"),
            Doc(allocated_amount=-15,run_status="Journal Draft Created",journal_entry="D2"),
            Doc(allocated_amount=-5,run_status="Posted",journal_entry="J2")]
        self.f.db.get_value.side_effect=lambda dt,name,field: 1 if name.startswith("J") else 0
        self.assertEqual(self.e._remaining_total_recovery(rule,Doc(name="CURRENT")),35)
        filters=self.f.get_all.call_args.kwargs["filters"]
        self.assertEqual(filters["allocation_rule"],["in",["NEW","OLD"]])
        self.assertEqual(filters["name"],["!=","CURRENT"])

    def test_pending_adjustment_prevents_second_adjustment(self):
        self.f.db.exists.return_value=True
        with self.assertRaises(Denied):
            self.e._prior_recovery(Doc(company="C",name="RULE"),
                Doc(name="NEW",run_type="Adjustment",period_start="2026-01-01",period_end="2026-01-31"),None)

    def test_negative_driver_never_becomes_positive_weight(self):
        self.e._active_targets=Mock(return_value=[Doc(name="A"),Doc(name="B")])
        self.e._driver_values=Mock(return_value=({"A":-50,"B":100},"Direct Expenditure Ratio"))
        result=self.e._target_amounts(Doc(allocation_method="Direct Expenditure Ratio"),Doc(),100)
        self.assertEqual([row[1] for row in result],[0,100])

    def test_duplicate_regular_period_blocked_before_preview(self):
        self.f.db.exists.return_value=True
        self.e.preview_run=Mock()
        with self.assertRaises(Denied):
            self.e.prepare_submission(Doc(name="R",allocation_rule="RULE",run_type="Regular",period_start="2026-01-01",period_end="2026-01-31"))
        self.e.preview_run.assert_not_called()

    def test_journal_vector_is_order_insensitive_and_reversible(self):
        self.f.get_meta.return_value=SimpleNamespace(has_field=lambda f:f in ("account","project","cost_center"))
        a=Doc(account="A",project="P",debit_in_account_currency=100,credit_in_account_currency=0)
        b=Doc(account="A",project="Q",debit_in_account_currency=0,credit_in_account_currency=100)
        doc=Doc(company="C",posting_date="2026-12-27",voucher_type="Journal Entry",accounts=[a,b])
        other=Doc(company="C",posting_date="2026-12-27",voucher_type="Journal Entry",accounts=[b,a])
        self.assertEqual(self.e._journal_hash(doc),self.e._journal_hash(other))
        b.project="OTHER"
        self.assertNotEqual(self.e._journal_vector(doc),self.e._journal_vector(Doc(accounts=[a,Doc(account="A",project="Q",credit_in_account_currency=100)])))
        reverse=Doc(accounts=[Doc(account=r.account,project=r.project,credit_in_account_currency=r.debit_in_account_currency,debit_in_account_currency=r.credit_in_account_currency) for r in doc.accounts])
        self.assertEqual(self.e._journal_vector(doc,reverse=True),self.e._journal_vector(reverse))

    def test_cancel_requires_handling_draft_and_protects_posted_original(self):
        doc=Doc(name="R",journal_entry="J",reversal_journal_entry=None,db_set=Mock())
        self.f.db.exists.return_value=False
        self.f.db.get_value.return_value=0
        with self.assertRaises(Denied):self.e.reverse_run(doc)
        self.f.db.get_value.return_value=1
        with self.assertRaises(Denied):self.e.reverse_run(doc)
        doc.reversal_journal_entry="REV"
        self.f.db.exists.return_value=True
        with self.assertRaises(Denied):self.e.reverse_run(doc)
        self.f.db.exists.return_value=False
        self.e.reverse_run(doc)
        doc.db_set.assert_any_call("run_status","Reversed",update_modified=False)

    def test_generated_journal_cannot_post_unlinked_or_cancel_directly(self):
        self.f.db.get_value.return_value=None
        with self.assertRaises(Denied):
            self.e.validate_linked_journal(Doc(docstatus=1,name="J",custom_qorg_source_doctype="Shared Cost Allocation Run"))
        self.f.db.get_value.return_value="R"
        with self.assertRaises(Denied):
            self.e.before_cancel_linked_journal(Doc(name="J"))


class PayrollEligibilityTests(Base):
    def setUp(self):
        super().setUp()
        self.patch=patch.dict(sys.modules,{P+"calculation":mod(P+"calculation",eligible_split=Mock())})
        self.patch.start();self.addCleanup(self.patch.stop)
        self.e=load(P+"eligibility","payroll_workforce_allocation/eligibility.py")

    def test_procurement_and_payroll_consume_same_pending_forecast(self):
        period=Doc(name="PER",from_date="2026-01-01",to_date="2026-12-31",allow_commitments=1)
        self.f.get_doc.return_value=Doc(name="B",project="P",line_cost=100)
        self.f.db.get_value.return_value="C"
        self.f.get_cached_value=Mock(return_value="USD")
        per="qorg.qorg.finance_period_control."
        pending=Mock(return_value=30)
        with patch.dict(sys.modules,{
            per+"service":mod("service",get_control_policy=lambda *a:"Stop",resolve_budget_period=lambda *a,**kw:(period,"Test")),
            per+"actuals":mod("actuals",actual_for_line=lambda *a:20),
            per+"period_balances":mod("period_balances",open_commitment_for_period=lambda *a:10),
            per+"currency_basis":mod("currency",line_rate=lambda *a:1,period_allocation_base=lambda *a:100),
            F+"commitments":mod("commitments",get_open_commitments=Mock()),
            S+"forecast":mod("forecast",pending_shared_cost=pending),
            "qorg.qorg.enterprise_foundation.effective_settings":mod("settings",get_company_effective_setting=Mock()),
        }):
            policy=load(per+"policy_v2","finance_period_control/policy_v2.py")
            policy.policy=lambda *a:"Stop"
            self.assertEqual(policy.evaluate("C","P","B","2026-02-01",40)["available_after"],0)
            with self.assertRaises(Denied):
                policy.evaluate("C","P","B","2026-02-01",41)
            self.assertEqual(self.e.available_budget("B",posting_date="2026-02-01")["available"],40)
            self.e.available_budget("B",posting_date="2026-02-01",exclude_shared_run="SELF")
            pending.assert_called_with("C","B",period.from_date,period.to_date,exclude_run="SELF")

    def test_inactive_budget_and_mismatched_grant_block(self):
        line=Doc(fields=("project","funding_agreement","status"),project="P",funding_agreement="AG",status="Inactive",is_group=0)
        self.f.get_doc.return_value=line
        codes=[i["code"] for i in self.e._budget_issues("B","P",None)]
        self.assertIn("BUDGET_NOT_APPROVED",codes)
        self.assertIn("BUDGET_AGREEMENT",codes)

    def test_suspended_funding_and_wrong_company_block(self):
        self.f.get_doc.return_value=Doc(fields=("status","project"),status="Suspended",company="OTHER",project="P",docstatus=1)
        self.assertEqual({i["code"] for i in self.e._agreement_issues("AG","P","2026-12-27","C")},{"AGREEMENT_COMPANY","AGREEMENT_INACTIVE"})


class AdvancesTests(Base):
    def test_closeout_blocks_approved_unposted_costs(self):
        with patch.dict(sys.modules,{F+"commitments":mod(F+"commitments",get_open_commitments=Mock()),
            F+"reconciliation":mod(F+"reconciliation",audit_financial_integrity=Mock())}):
            m=load(F+"closeout","finance_budget_grants/closeout.py")
        m._project_count=Mock(side_effect=lambda dt,*a: 2 if dt in ("Shared Cost Allocation Run","Service Allowance Accrual") else 0)
        add=Mock()
        m._document_checks("P",add)
        self.assertTrue(any(c.args[:2]==("PENDING_SHARED_COST_POSTING","Blocked") for c in add.call_args_list))
        self.assertTrue(any(c.args[:2]==("PENDING_ALLOWANCE_POSTING","Blocked") for c in add.call_args_list))

    def test_qorg_project_links_deduplicate_and_separate_currency(self):
        with patch.dict(sys.modules,{F+"commitments":mod(F+"commitments",get_open_commitments=Mock()),
            F+"reconciliation":mod(F+"reconciliation",audit_financial_integrity=Mock())}):
            m=load(F+"closeout","finance_budget_grants/closeout.py")
        self.f.get_meta.return_value=SimpleNamespace(has_field=lambda f:f in ("project","qorg_project","advance_amount","paid_amount","claimed_amount","return_amount"))
        a=Doc(name="A",currency="USD",advance_amount=100,paid_amount=100,claimed_amount=50,return_amount=10)
        b=Doc(name="B",currency="EUR",advance_amount=200,paid_amount=0,claimed_amount=0,return_amount=0)
        self.f.get_all.side_effect=lambda dt,**kw:[a] if "project" in kw["filters"] else [a,b]
        self.assertEqual(m._advance_balances("P"),{"USD":40,"EUR":200})
