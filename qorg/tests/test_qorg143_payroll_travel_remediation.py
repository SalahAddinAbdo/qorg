"""Batch 7 local regression tests; mocks are not a live HRMS or GL."""
import sys
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod
from qorg.tests.test_qorg143_remediation import Record, load

TRAVEL="qorg.qorg.employee_mobility"
PAYROLL="qorg.qorg.payroll_workforce_allocation"

class TravelSettlementTests(Base):
    def setUp(self):
        super().setUp()
        self.u.flt=lambda value, precision=None: round(float(value or 0),precision) if precision is not None else float(value or 0)
        self.m=load(TRAVEL+".travel_finance","employee_mobility/travel_finance.py")
        self.request=Doc(name="TR1",company="C1",employee="E1",qorg_returned=1,qorg_funding=[],costings=[])
        self.f.get_cached_value=Mock(return_value="USD")
        self.f.get_meta.return_value=Doc(("base_grand_total",)).meta
        self.advances=[]
        self.claims=[]
        self.f.get_all.side_effect=lambda dt,**kw: self.advances if dt=="Employee Advance" else self.claims
    def advance(self,**kw):
        fields=dict(name="A1",docstatus=1,status="Paid",advance_amount=300,paid_amount=300,claimed_amount=270,return_amount=0,currency="USD",exchange_rate=1,employee="E1",company="C1")
        fields.update(kw);self.advances.append(Record(**fields))
    def claim(self,**kw):
        fields=dict(name="EC1",docstatus=1,status="Unpaid",approval_status="Approved",base_grand_total=200,total_amount_reimbursed=100,base_total_sanctioned_amount=470,currency="USD",employee="E1",company="C1")
        fields.update(kw);self.claims.append(Record(**fields))
    def test_payment_amount_uses_party_currency_and_rejects_excess(self):
        self.assertEqual(self.m.validate_payment_amount(3, 5, 2), 3)
        self.assertEqual(self.m.validate_payment_amount(5, 5, 2), 5)
        for amount in (0, -1, 5.01, 10, float("inf")):
            with self.subTest(amount=amount), self.assertRaises(Denied):
                self.m.validate_payment_amount(amount, 5, 2)

    def test_payment_capacity_uses_native_party_account_currency(self):
        doc = Record(name="EC1", currency="EUR")
        native="hrms.overrides.employee_payment_entry"
        utils="erpnext.accounts.utils"
        balance=Mock(return_value=(8,5))
        account_currency=Mock(return_value="EUR")
        with patch.dict(sys.modules, {
            native: mod(native, get_grand_total_and_outstanding_amount=balance,
                        get_party_account=Mock(return_value="EUR Payable")),
            utils: mod(utils, get_account_currency=account_currency),
        }):
            self.assertEqual(self.m.payment_capacity(doc),(8,5))
        account_currency.assert_called_once_with("EUR Payable")
        balance.assert_called_once_with(doc,None,"EUR")

    def test_travel_payment_rechecks_aggregate_at_submit_and_allows_cancel(self):
        masters=TRAVEL+".workflow_masters"
        with patch.dict(sys.modules,{masters:mod(masters,ensure_workflow_masters=Mock())}):
            workflow=load(TRAVEL+".travel_workflow","employee_mobility/travel_workflow.py")
        payment=Record(doctype="Payment Entry",payment_type="Pay",company="C1",party="E1",
                       references=[Record(reference_doctype="Expense Claim",reference_name="EC1",allocated_amount=3),
                                   Record(reference_doctype="Expense Claim",reference_name="EC1",allocated_amount=3)])
        source=Record(docstatus=1,company="C1",employee="E1")
        self.f.get_doc.return_value=source
        self.f.get_precision=Mock(return_value=2)
        self.f.db.get_value.side_effect=lambda dt,name,field,**kw: (
            Record(workflow_state="Approved") if dt=="Travel Request" else
            "TR1" if field=="qorg_travel_request" else name
        )
        with patch.object(workflow,"linked_travel_names",return_value={"TR1"}), \
                patch.object(self.m,"payment_capacity",return_value=(8,5)):
            with self.assertRaises(Denied):
                workflow.guard_closed_travel_payment(payment,"before_submit")
            payment.references[1]["allocated_amount"]=2
            workflow.guard_closed_travel_payment(payment,"before_submit")
            source["docstatus"]=2
            with self.assertRaises(Denied):
                workflow.guard_closed_travel_payment(payment,"before_submit")
            workflow.guard_closed_travel_payment(payment,"before_cancel")

    def test_returned_advance_outstanding(self):
        self.advance()
        self.assertEqual(self.m.settlement_values(self.request)["qorg_recoverable_total"],30)
    def test_advance_return_removes_recoverable(self):
        self.advance(return_amount=30)
        self.assertEqual(self.m.settlement_values(self.request)["qorg_settlement_status"],"Settled")
    def test_native_claim_balance_no_double_advance_deduction(self):
        self.advance(return_amount=30);self.claim()
        self.assertEqual(self.m.settlement_values(self.request)["qorg_payable_total"],100)
    def test_zero_cost_returned_can_settle(self):
        self.assertEqual(self.m.settlement_values(self.request)["qorg_settlement_status"],"Settled")
    def test_draft_claim_blocks_settlement(self):
        self.claim(docstatus=0)
        self.assertEqual(self.m.settlement_values(self.request)["qorg_settlement_status"],"Partially Settled")
    def test_foreign_advance_uses_own_rate(self):
        self.advance(currency="EUR",base_paid_amount=600)
        values=self.m.settlement_values(self.request)
        self.assertEqual(values["qorg_recoverable_total"],60)
        self.assertEqual(values["qorg_advance_paid"],600)
    def test_foreign_claim_partial_reimbursement_in_claim_currency(self):
        self.claim(currency="EUR",exchange_rate=2,total_amount_reimbursed=35)
        self.assertEqual(self.m.settlement_values(self.request)["qorg_payable_total"],130)
        for call in self.f.get_all.call_args_list:
            fields=call.kwargs["fields"]
            self.assertNotIn("base_total_amount_reimbursed",fields)
            if call.args[0]=="Employee Advance":
                self.assertNotIn("exchange_rate",fields)

    def test_unpaid_foreign_advance_does_not_need_a_payment_rate(self):
        self.advance(currency="EUR",paid_amount=0,claimed_amount=0,status="Unpaid")
        self.assertEqual(self.m.settlement_values(self.request)["qorg_settlement_status"],"Advance Pending")

    def test_no_fictitious_foreign_paid_amount(self):
        self.advance(currency="EUR",base_paid_amount=0)
        with self.assertRaises(Denied):
            self.m.settlement_values(self.request)

    def test_wrong_employee_blocked(self):
        self.advance(employee="E2")
        with self.assertRaises(Denied):self.m.settlement_values(self.request)
    def test_direct_cost_excluded_from_employee_claim(self):
        self.request.costings=[Record(name="COST",qorg_currency="USD",qorg_exchange_rate=1,qorg_approved_amount=100)]
        self.request.qorg_funding=[Record(cost_row="COST",payment_responsibility="Organization",settlement_method="Direct Payment",base_amount=60)]
        self.assertEqual(self.m.employee_costs(self.request)[0][1],40)
        self.assertEqual(self.m.settlement_values(self.request)["qorg_settlement_status"],"Partially Settled")
    def test_zero_advance_percentage_honored(self):
        self.request.qorg_funding=[Record(currency="USD",settlement_method="Employee Advance",payment_responsibility="Employee",amount=100)]
        self.f.db.get_single_value.return_value=0
        self.assertEqual(self.m._advance_limits(self.request)["USD"],0)
    def test_grand_total_fallback_uses_exchange_rate(self):
        self.f.get_meta.return_value=Doc(("grand_total",)).meta
        self.claim(currency="EUR",grand_total=100,exchange_rate=2,total_amount_reimbursed=25)
        self.assertEqual(self.m.settlement_values(self.request)["qorg_payable_total"],150)

class PayrollReservationTests(Base):
    def setUp(self):
        super().setUp()
        self.u.flt=lambda value, precision=None: round(float(value or 0),precision) if precision is not None else float(value or 0)
        self.source=PAYROLL+".eligibility"
        self.rec="qorg.qorg.finance_period_control.source_reconciliation"
        self.patcher=patch.dict(sys.modules,{self.source:mod(self.source,available_budget=Mock(return_value={"available":100,"period":"P1","policy":"P"})),self.rec:mod(self.rec,bounded_key=lambda x:x,reverse_capacity=lambda ledger,row:row.amount)})
        self.patcher.start();self.addCleanup(self.patcher.stop)
        self.m=load(PAYROLL+".reservations","payroll_workforce_allocation/reservations.py")
        self.run=Doc(name="R1",company="C1",posting_date="2026-06-01",result_rows=[Record(budget_line="L1",component_classification="Allocable Earning",company_currency_amount=40),Record(budget_line="L1",component_classification="Employee Deduction",company_currency_amount=20)])
    def test_groups_only_costs_in_base_currency(self):
        self.assertEqual(self.m._groups(self.run),{"L1":40})
    def test_canonical_ledger_child_created(self):
        self.f.db.get_value.side_effect=[None,"C1"]
        self.f.get_doc.return_value=Record(project="P")
        self.f.get_cached_value=Mock(return_value="USD")
        ledger=Mock();self.f.new_doc=Mock(return_value=ledger)
        self.m._reserve(self.run,"L1",40)
        self.assertEqual(ledger.append.call_args.args[0],"entries")
        event=ledger.append.call_args.args[1]
        self.assertEqual((event["stage"],event["direction"],event["base_amount"]),("Reserved","Increase",40))
        ledger.insert.assert_called_once_with(ignore_permissions=True)
    def test_mismatched_existing_reservation_denied(self):
        old=Record(reference_doctype="Payroll Allocation Run",reference_name="R1",stage="Reserved",direction="Increase",amount=30)
        with patch.object(self.m,"_ledger",return_value=(Record(entries=[old]),"KEY")):
            with self.assertRaises(Denied):self.m._reserve(self.run,"L1",40)
    def test_missing_reservation_denies_post(self):
        with patch.object(self.m,"_ledger",return_value=(None,"KEY")):
            with self.assertRaises(Denied):self.m.verify_reservation(self.run)

if __name__=="__main__":
    import unittest
    unittest.main()
