"""Source regressions for native claim dimensions, settlement and HR links."""
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod
from qorg.tests.test_qorg143_remediation import load, Record

M="qorg.qorg.employee_mobility."
C="qorg.qorg.cost_distribution."
H="qorg.qorg.employee_lifecycle."


class IntegrationTests(Base):
    def setUp(self):
        super().setUp()
        self.u.flt=lambda x,p=None: float(x or 0) if p is None else round(float(x or 0),p)
        self.u.add_days=Mock()
        self.u.add_months=Mock()

    def test_gl_amounts_are_conserved_in_three_currencies(self):
        m=load(C+"gl","cost_distribution/gl.py")
        m.eligible=lambda row:True
        rows=[Record(source_row="R",allocated_amount=x,project="P",budget_line=str(x)) for x in (30,70)]
        doc=Doc(("custom_cost_distributions",),custom_cost_distributions=rows)
        gl=Record(voucher_detail_no="R",debit=300,debit_in_account_currency=200,debit_in_transaction_currency=100)
        result=m.split_gl_map(doc,[gl])
        for field in ("debit","debit_in_account_currency","debit_in_transaction_currency"):
            self.assertAlmostEqual(sum(r[field] for r in result),gl[field])
        self.assertEqual(result[0]["debit_in_transaction_currency"],30)

    def test_travel_funding_uses_claim_currency_and_one_key(self):
        with patch.dict(sys.modules,{C+"inheritance":mod("source",ensure_source_key=lambda row:"KEY")}):
            m=load(M+"cost_distribution","employee_mobility/cost_distribution.py")
            cost=Doc(name="C",qorg_exchange_rate=2)
            m.employee_costs=lambda x:[(cost,100)]
            row=Doc(name="ROW",qorg_travel_cost_row="C",sanctioned_amount=80,precision=lambda f:2)
            claim=Doc(("custom_cost_distributions",),currency="EUR",exchange_rate=3,expenses=[row])
            claim.append=lambda f,v:claim[f].append(v)
            request=Doc(name="TR",qorg_funding=[Doc(cost_row="C",base_amount=amt,project="P",budget_line=str(amt)) for amt in (50,150)])
            m.sync_claim(claim,request)
            self.assertEqual([(r["source_key"],r["allocated_amount"],r["base_amount"]) for r in claim.custom_cost_distributions],
                             [("KEY",20,60),("KEY",60,180)])

    def test_advance_refund_is_not_reallocated(self):
        m=load(M+"travel_finance","employee_mobility/travel_finance.py")
        self.f.get_all.return_value=["A"]
        self.f.new_doc=Mock(return_value=Doc(advances=[Doc(unclaimed_amount=100,return_amount=40,exchange_rate=3,as_dict=lambda:{})]))
        claim=Doc(expenses=[Doc(sanctioned_amount=90)],exchange_rate=2,append=Mock())
        with patch.dict(sys.modules,{"hrms.hr.doctype.expense_claim.expense_claim":mod("claim",get_expense_claim_advances=Mock())}):
            m._append_travel_advances(claim,"T","EUR")
        self.assertEqual(claim.append.call_args.args[1],{"allocated_amount":60,"base_allocated_amount":120})

    def test_before_commit_deduplicates_and_reloads_final_state(self):
        m=load(M+"travel_finance","employee_mobility/travel_finance.py")
        self.f.local=SimpleNamespace()
        self.f.get_doc.return_value=Doc(docstatus=1)
        m._store_settlement=Mock()
        with patch.dict(sys.modules,{M+"travel_workflow":mod("workflow",linked_travel_names=lambda d:{"TR"})}):
            for _ in range(2):m.refresh_linked_settlements(Doc())
        self.f.db.before_commit.add.assert_called_once()
        m._store_settlement.assert_not_called()
        self.f.db.before_commit.add.call_args.args[0]()
        m._store_settlement.assert_called_once()

    def test_supervisor_confirmation_and_invalid_offer(self):
        m=load(H+"service","employee_lifecycle/service.py")
        doc=Doc(status="Commenced",appointment_letter="A",actual_commencement_date="2026-01-01",company="C")
        with self.assertRaises(Denied):m._validate_commencement_gate(doc)
        doc.supervisor_confirmed_by="U"
        doc.job_offer="O"
        self.f.get_doc.return_value=Doc(docstatus=1,status="Rejected")
        with self.assertRaises(Denied):m._validate_commencement_gate(doc)
        for draft_status, response in ((0,"Accepted"), (1,"Awaiting Response")):
            self.f.get_doc.return_value=Doc(docstatus=draft_status,status=response,company="C")
            with self.assertRaises(Denied):m._validate_commencement_gate(doc)
        self.f.get_doc.return_value=Doc(docstatus=1,status="Accepted",company="C")
        m._validate_commencement_gate(doc)

    def test_follow_up_requires_matching_submitted_result(self):
        m=load(H+"training","employee_lifecycle/training.py")
        event=Doc(docstatus=1,employees=[Doc(employee="A")])
        result=Doc(docstatus=0,training_event="T",employees=[Doc(employee="A")])
        self.f.get_doc.side_effect=lambda dt,*a,**k:event if dt=="Training Event" else result
        self.f.db.exists.return_value=False
        doc=Doc(get_doc_before_save=lambda:None,training_event="T",training_result="R",employee="A",status="Open")
        with self.assertRaises(Denied):m.validate_follow_up(doc)
        result.docstatus=1
        m.validate_follow_up(doc)
        result.employees=[Doc(employee="B")]
        with self.assertRaises(Denied):m.validate_follow_up(doc)

    def test_duplicate_result_participants_rejected(self):
        m=load(H+"training","employee_lifecycle/training.py")
        self.f.get_doc.return_value=Doc(("qorg_training_pass_score",),employees=[Doc(employee="A")])
        for names in (("A","A"),("B",)):
            with self.assertRaises(Denied):
                m.apply_training_result(Doc(training_event="T",employees=[Doc(employee=n) for n in names]))

    def test_partial_approval_uses_native_sanctioned_values(self):
        calculate=Mock(return_value=[dict(target=Doc(project="P",allocation_percentage=100),
                                         allocated_amount=60,base_amount=180)])
        with patch.dict(sys.modules,{
            "qorg.qorg.enterprise_foundation.feature_gates":mod("g",company_gate_enabled=lambda *a:True),
            C+"resolver":mod("r",resolve_profile=lambda **kw:Doc(auto_apply=1)),
            C+"calculations":mod("c",calculate_targets=calculate),
            C+"validation":mod("v",validate_distribution_rows=Mock()),
            C+"lifecycle":mod("l",write_ledger=Mock(),cancel_ledger=Mock(),source_hash=Mock()),
            C+"inheritance":mod("i",ensure_source_key=Mock(),inherited_rows=lambda *a:[]),
        }):
            common=load(C+"adapters.common","cost_distribution/adapters/common.py")
            row=Doc(custom_distribution_source_key="K",amount=100,base_amount=300,
                    sanctioned_amount=60,base_sanctioned_amount=180,as_dict=lambda **kw:{})
            claim=Doc(("custom_cost_distributions",),doctype="Expense Claim",posting_date="2026-01-01",
                      approval_status="Approved",exchange_rate=3,expenses=[row],append=Mock())
            common.before_validate(claim,"validate")
            self.assertEqual(calculate.call_args.args[1:],(60,180))
            alloc=claim.append.call_args.args[1]
            self.assertEqual((alloc["source_amount"],alloc["source_base_amount"],alloc["exchange_rate"]),(60,180,3))


    def test_multi_payment_return_consumed_only_once(self):
        m=load(M+"travel_finance","employee_mobility/travel_finance.py")
        claim=Doc(employee="E",company="C",currency="EUR")
        payments=[Doc(unclaimed_amount=50,return_amount=60,reference_type="Payment Entry",
                      reference_name=f"P{i}",advance_account="A",exchange_rate=2) for i in range(3)]
        def holder(*a):
            return Doc(advances=[Doc(**payment) for payment in payments])
        self.f.new_doc=holder
        with patch.dict(sys.modules,{"hrms.hr.doctype.expense_claim.expense_claim":mod("claim",get_expense_claim_advances=Mock())}):
            rows=m._payment_rows(claim,"ADV")
            self.assertEqual([r.return_amount for r in rows],[50,10,0])
            claim.advances=[Doc(employee_advance="ADV",reference_type="Payment Entry",
                reference_name="P1",advance_account="A",exchange_rate=2,allocated_amount=40)]
            m.validate_payment_allocations(claim)
            claim.advances.append(claim.advances[0])
            with self.assertRaises(Denied):
                m.validate_payment_allocations(claim)
            claim.advances=claim.advances[:1]
            claim.advances[0].allocated_amount=41
            with self.assertRaises(Denied):
                m.validate_payment_allocations(claim)

    def test_accrual_split_validation_uses_net_and_base(self):
        m=load(C+"validation","cost_distribution/validation.py")
        self.f.db.get_value.return_value="C"
        doc=Doc(doctype="Service Allowance Accrual",company="C",
            cost_distributions=[Doc(source_key="K",project="P",allocated_amount=90,
                base_amount=180,allocation_percentage=100)])
        source=Doc(net_payable=90,gross_amount=100,base_amount=180)
        m.validate_distribution_rows(doc,"cost_distributions",{"K":source})
        doc.cost_distributions[0].allocated_amount=100
        with self.assertRaises(Denied):
            m.validate_distribution_rows(doc,"cost_distributions",{"K":source})
