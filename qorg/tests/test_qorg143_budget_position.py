import sys
import unittest
from datetime import date
from unittest.mock import Mock, patch

from qorg.tests.test_qorg143_remediation import fake_frappe, load
from qorg.tests.test_qorg143_finance_remediation import Row, mod

F = "qorg.qorg.finance_period_control."


class BudgetPositionTests(unittest.TestCase):
    def setUp(self):
        self.fr, self.utils = fake_frappe()
        self.utils.now = lambda: "2026-06-15 12:00:00"
        self.fr._ = lambda s: s
        self.fr.whitelist = lambda **kw: lambda fn: fn
        self.fr.throw = Mock(side_effect=ValueError)
        self.actual = Mock(return_value=30)
        self.committed = Mock(return_value={"open_commitment":40})
        self.gate = Mock(return_value=True)
        ctx = patch.dict(sys.modules, {
            "frappe": self.fr, "frappe.utils": self.utils,
            F+"actuals":mod("actuals", actual_for_line=self.actual, account_clause=lambda b: "1"),
            F+"currency_basis":mod("currency", line_rate=lambda l,c:1),
            "qorg.qorg.finance_budget_grants.commitments":mod("ledger",commitment_snapshot=self.committed),
            "qorg.qorg.enterprise_foundation.feature_gates":mod("gate",company_gate_enabled=self.gate),
        })
        ctx.start()
        self.addCleanup(ctx.stop)
        self.m = load(F+"budget_position","finance_period_control/budget_position.py")

    def test_lifetime_position_is_not_enforcement_dependent(self):
        line=Row(name="B",project="P",is_group=0,status="Approved",line_cost=100,recognition_basis="Asset Acquisition",
                 check_permission=Mock(),has_permission=Mock(return_value=True))
        self.fr.get_doc=Mock(return_value=line)
        self.fr.db.get_value.return_value="C"
        self.fr.get_cached_value=Mock(return_value="USD")
        self.m._pending_claims=Mock(return_value=10)
        self.m._pending_accruals=Mock(return_value=5)
        self.m.pending_shared_cost=Mock(return_value=7)
        result=self.m.get_budget_position("B")
        self.assertEqual(result["posted_actual"],30)
        self.assertEqual(result["expected_additional"],62)
        self.assertEqual(result["available_after_expected"],8)
        self.assertEqual(result["remaining_after_actual"],70)
        line.check_permission.assert_called_once_with("read")
        self.actual.assert_called_once_with("C","B","1900-01-01","9999-12-31","Asset Acquisition")

    def test_pending_claim_direct_split_and_zero_sanctioned(self):
        doc=Row(currency="USD",approval_status="Approved",expenses=[
            Row(name="a",base_sanctioned_amount=80,budget_line="DIRECT"),
            Row(name="b",base_sanctioned_amount=0,budget_line="ZERO")],
            custom_cost_distributions=[Row(source_row="a",allocated_amount=25,budget_line="A"),
                                       Row(source_row="a",allocated_amount=75,budget_line="B")])
        self.assertEqual(list(self.m._claim_amounts(doc,"USD")),[("A",20),("B",60),("ZERO",0)])
        self.gate.return_value=False
        self.assertEqual(list(self.m._claim_amounts(doc,"USD")),[("DIRECT",80),("ZERO",0)])

    def test_accrual_forecast_uses_generated_debit_amount(self):
        d=Row(currency="EUR",exchange_rate=2,lines=[
            Row(name="r",include=1,allocation_treatment="Split Distribution",net_payable=50),
            Row(name="s",include=1,allocation_treatment="Direct",net_payable=10,budget_line="C"),
            Row(name="t",include=0)],cost_distributions=[
            Row(source_row="r",budget_line="A",allocated_amount=30),
            Row(source_row="r",budget_line="B",allocated_amount=20)])
        self.assertEqual(list(self.m._accrual_amounts(d,"USD")),[("A",60),("B",40),("C",20)])

    def test_shared_forecast_excludes_posted_reversed_and_own_run(self):
        m=load("qorg.qorg.shared_cost_allocation.forecast","shared_cost_allocation/forecast.py")
        self.fr.db.exists.return_value=True
        self.fr.get_all=Mock(side_effect=[
            [Row(parent="A",allocated_amount=30),Row(parent="A",allocated_amount=-10),
             Row(parent="B",allocated_amount=50),Row(parent="C",allocated_amount=20),
             Row(parent="D",allocated_amount=40)],
            [Row(name="A",journal_entry=None),Row(name="B",journal_entry="J"),
             Row(name="C",journal_entry=None)]])
        self.fr.db.get_value.return_value=1
        self.assertEqual(m.pending_shared_cost("C","BL","2026-01-01","2026-01-31",exclude_run="C"),30)
        filters=self.fr.get_all.call_args_list[1].kwargs["filters"]
        self.assertEqual(filters["docstatus"],1)
        self.assertEqual(filters["run_status"],["in",["Approved","Journal Draft Created"]])
        self.assertEqual(filters["posting_date"],["between",["2026-01-01","2026-01-31"]])

    def test_accrual_journal_rejects_changed_payee_even_without_budget_line(self):
        m=load("qorg.qorg.service_allowance.events","service_allowance/events.py")
        self.fr.get_meta=Mock(return_value=Row(has_field=lambda n:True))
        self.fr.get_cached_value=Mock(return_value="USD")
        source=Row(docstatus=1,company="C",posting_date="2026-06-15",currency="USD",
                   journal_entry="J",get_source_hash=lambda:"hash",cost_distributions=[],
                   lines=[Row(include=1,allocation_treatment="Direct",net_payable=50,
                              expense_account="EXP",payable_account="PAY",supplier="SUP",budget_line=None)])
        self.fr.get_doc=Mock(return_value=source)
        debit=Row(account="EXP",debit=50,credit=0,precision=lambda f:2)
        credit=Row(account="PAY",debit=0,credit=50,party_type="Supplier",party="SUP")
        journal=Row(name="J",company="C",docstatus=1,posting_date="2026-06-15",voucher_type="Journal Entry",
                    custom_qorg_source_doctype="Service Allowance Accrual",
                    custom_qorg_source_name="ACC",custom_qorg_source_hash="hash",accounts=[debit,credit])
        m.validate_generated_journal(journal)
        credit.party="OTHER"
        with self.assertRaises(ValueError):
            m.validate_generated_journal(journal)
        credit.party="SUP"
        debit.debit=100
        credit.credit=100
        with self.assertRaises(ValueError):
            m.validate_generated_journal(journal)

    def test_effective_account_rule_dates_partition_inclusively(self):
        m=load(F+"account_policy","finance_period_control/account_policy.py")
        self.fr.get_single=Mock(return_value=Row(use_account_rules=1,account_rules=[
            Row(enabled=1,company="C",recognition_type="Expense",effective_from="2026-01-10",effective_to="2026-01-20")]))
        self.assertEqual(m.recognition_windows("C","2026-01-01","2026-01-31","Expense Only"),[
            (date(2026,1,1),date(2026,1,9)),(date(2026,1,10),date(2026,1,20)),(date(2026,1,21),date(2026,1,31))])
