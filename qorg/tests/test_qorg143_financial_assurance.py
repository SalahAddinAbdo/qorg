"""Financial lifecycle regressions using source functions and explicit Frappe doubles."""
from unittest.mock import Mock, patch
import unittest

from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod
from qorg.tests.test_qorg143_remediation import load

FIN = "qorg.qorg.finance_budget_grants."
PER = "qorg.qorg.finance_period_control."


class TransferTests(Base):
    def setUp(self):
        super().setUp()
        self.f.get_cached_value = Mock(return_value="USD")
        modules = {
            FIN+"actuals": mod(FIN+"actuals", get_posted_actual=Mock(return_value=0)),
            FIN+"commitments": mod(FIN+"commitments", get_open_commitments=Mock(return_value={"open_commitment": 0})),
            FIN+"currency": mod(FIN+"currency", currency_precision=lambda *a: 2, quantize=lambda amount, precision: round(amount, precision)),
            PER+"actuals": mod(PER+"actuals", actual_for_line=Mock(return_value=0)),
            PER+"currency_basis": mod(PER+"currency_basis", line_rate=lambda line, base: line.get("exchange_rate") or 1),
            PER+"period_balances": mod(PER+"period_balances", open_commitment_for_period=Mock(return_value=0)),
            PER+"budget_position": mod(PER+"budget_position", pending_document_estimates=Mock(return_value=0)),
        }
        self.patch = patch.dict("sys.modules", modules)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.t = load(FIN+"budget_transfers", "finance_budget_grants/budget_transfers.py")
        self.t._transferred_out = Mock(return_value=0)
        self.f.db.get_value.return_value = "COMP"
        self.f.db.exists.return_value = False
        self.lines = {name: self.line(name) for name in ("A", "B", "C")}
        self.period = Doc(name="P1", company="COMP", status="Open", from_date="2026-01-01", to_date="2026-12-31")
        self.f.get_doc.side_effect = lambda dt, name, **kw: self.lines[name] if dt == "Budget Line" else self.period

    def line(self, name, amount=100):
        row = Doc(name=name+"-P1", budget_period="P1", currency="USD", allocated_amount=amount)
        row.db_set = lambda field, value: row.set(field, value)
        line = Doc(name=name, project="P", is_group=0, status="Approved", allow_budget_transfer=1,
                   currency="USD", line_cost=amount, original_approved_amount=amount, flexibility_percent=10,
                   period_allocations=[row], exchange_rate=1)
        line.db_set = lambda values: line.update(values)
        line._rollup_project_groups = Mock()
        return line

    def request(self, *triples):
        rows = [Doc(source_budget_line=a, target_budget_line=b, transfer_amount=amount, budget_period="P1") for a,b,amount in triples]
        for row in rows:
            row.db_set = lambda values, r=row: r.update(values)
        doc = Doc(name="PCR", project="P", status="Approved", docstatus=1, budget_transfer_required=1, budget_transfer_rows=rows)
        doc.db_set = lambda values: doc.update(values)
        return doc

    def test_aggregate_source_and_donor_threshold(self):
        doc = self.request(("A","B",6),("A","C",6))
        self.t.validate_budget_transfer(doc)
        self.assertEqual(doc.budget_transfer_amount,12)
        self.assertEqual(doc.donor_approval_required,1)
        self.assertEqual(doc.budget_transfer_rows[1].source_previous_amount,94)
        self.assertEqual(doc.budget_transfer_rows[1].source_new_amount,88)

    def test_aggregate_overrun_and_incoming_not_available(self):
        for doc in (self.request(("A","B",60),("A","C",50)), self.request(("B","A",50),("A","C",110))):
            with self.assertRaises(Denied):
                self.t.validate_budget_transfer(doc)

    def test_period_commitments_and_closed_period(self):
        self.t.open_commitment_for_period.return_value=95
        with self.assertRaises(Denied):
            self.t.validate_budget_transfer(self.request(("A","B",10)))
        self.t.open_commitment_for_period.return_value=0
        self.period.status="Closed"
        with self.assertRaises(Denied):
            self.t.validate_budget_transfer(self.request(("A","B",10)))

    def test_transfer_cannot_spend_pending_shared_allocation(self):
        pending=Mock(return_value=95)
        with patch.dict("sys.modules",{"qorg.qorg.shared_cost_allocation.forecast":mod("forecast",pending_shared_cost=pending)}):
            with self.assertRaises(Denied):
                self.t.validate_budget_transfer(self.request(("A","B",10)))
        pending.assert_called_once_with("COMP","A")

    def test_transfer_protects_expected_expenses_in_line_currency_and_period(self):
        from qorg.qorg.finance_period_control.budget_position import pending_document_estimates
        pending_document_estimates.return_value=190
        self.lines["A"].exchange_rate=2
        self.lines["B"].exchange_rate=2
        with self.assertRaises(Denied):
            self.t.validate_budget_transfer(self.request(("A","B",10)))
        pending_document_estimates.assert_called_with("COMP", {"A"}, "USD")
        pending_document_estimates.side_effect=lambda company,names,currency,*dates: 190 if dates else 0
        with self.assertRaises(Denied):
            self.t.validate_budget_transfer(self.request(("A","B",10)))
        pending_document_estimates.assert_called_with("COMP", {"A"}, "USD", "2026-01-01", "2026-12-31")

    def test_zero_flexibility_and_evidence(self):
        self.lines["A"].flexibility_percent=0
        doc = self.request(("A","B",1))
        self.t.validate_budget_transfer(doc)
        self.assertEqual(doc.donor_approval_required,1)
        doc.donor_approval_status="Approved"
        with self.assertRaises(Denied):
            self.t.require_donor_authorization(doc)
        doc.donor_approval_reference="Donor letter 123"
        self.t.require_donor_authorization(doc)

    def test_zero_budget_no_fallback(self):
        self.lines["A"]=self.line("A",0)
        self.lines["A"].current_approved_amount=100
        with self.assertRaises(Denied):
            self.t.validate_budget_transfer(self.request(("A","B",1)))

    def test_invalid_scope_rate_and_disable(self):
        for field, value in (("status","Draft"),("is_group",1),("project","OTHER"),("allow_budget_transfer",0),("currency","EUR"),("exchange_rate",2)):
            with self.subTest(field=field):
                self.lines["B"]=self.line("B")
                self.lines["B"][field]=value
                with self.assertRaises(Denied):
                    self.t.validate_budget_transfer(self.request(("A","B",1)))

    def test_apply_updates_period_totals_and_audit(self):
        doc=self.request(("A","B",7))
        self.f.get_doc.side_effect=lambda dt, name=None, **kw: (
            Doc(insert=lambda **kw: Doc(name="AUDIT",applied_on="now")) if isinstance(dt, dict)
            else self.lines[name] if dt=="Budget Line" else self.period)
        sync=Mock()
        with patch.dict("sys.modules", {
            PER+"budget_sync":mod(PER+"budget_sync",mark_unsynced=sync),
            PER+"budget_refresh":mod(PER+"budget_refresh",mark_lines=Mock()),
            PER+"service":mod(PER+"service",get_control_policy=lambda *a:"Disabled"),
        }):
            self.t.apply_approved_budget_transfer(doc)
        self.assertEqual(self.lines["A"].period_allocations[0].allocated_amount,93)
        self.assertEqual(self.lines["B"].period_allocations[0].allocated_amount,107)
        self.assertEqual(self.lines["A"].line_cost,93)
        self.assertEqual(self.lines["B"].current_approved_amount,107)
        self.assertEqual(doc.budget_transfer_audit,"AUDIT")
        self.assertEqual(sync.call_count,2)
        self.lines["A"]._rollup_project_groups.assert_called_once()

    def test_duplicate_already_implemented(self):
        self.f.db.exists.return_value=True
        with self.assertRaises(Denied):
            self.t.apply_approved_budget_transfer(self.request(("A","B",1)))

    def test_apply_rechecks_donor_and_available(self):
        doc=self.request(("A","B",6))
        self.t.validate_budget_transfer(doc)
        self.t._transferred_out.return_value=8
        with self.assertRaises(Denied):
            self.t.apply_approved_budget_transfer(doc)

    def test_existing_agreement_is_not_overwritten(self):
        project=Doc(custom_funding_sources=[Doc(name="OTHER-ROW",donor="D",funding_agreement="OTHER-AGREEMENT")])
        self.f.get_doc.side_effect=None
        self.f.get_doc.return_value=project
        self.t.sync_funding_agreement_to_project(Doc(name="AG",docstatus=1,project="P",donor="D"))
        self.f.db.set_value.assert_not_called()


class ProjectFundingCurrencyTests(Base):
    def setUp(self):
        super().setUp()
        self.u.flt=lambda v,p=None: round(float(v or 0),p) if p is not None else float(v or 0)
        self.rate=Mock(return_value=Doc(rate=0.5))
        self.patch=patch.dict("sys.modules", {FIN+"currency":mod("currency",
            company_currency=lambda company:"USD",currency_precision=lambda *a:2,
            quantize=lambda amount,precision:round(amount,precision),resolve_exchange_rate=self.rate)})
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.m=load(FIN+"project_funding","finance_budget_grants/project_funding.py")
        self.agreement=Doc(name="A",company="C",project="P",donor="D",agreement_currency="EUR",
                           agreement_amount=100,exchange_rate=2,exchange_rate_date="2026-01-01")

    def row(self, **kw):
        return Doc(**(dict(name="R",idx=1,funding_status="Approved",donor_currency="EUR",
            approved_amount_donor_currency=100,exchange_rate=2)|kw))

    def test_rate_is_in_project_currency_not_company_currency(self):
        for currency,rate in (("EUR",1),("USD",2),("GBP",1)):
            project=Doc(name="P",company="C",custom_project_currency=currency)
            row=self.row()
            self.m.hydrate_source_row(row,self.agreement,project)
            self.assertEqual(row.exchange_rate,rate)
            self.assertEqual(row.project_currency,currency)
        self.rate.assert_called_once_with("USD","GBP","2026-01-01")

    def test_approved_total_and_proportions_exclude_potential_rows(self):
        rows=[self.row(name="A"),self.row(name="B",approved_amount_donor_currency=50,funding_status="Partially Approved"),
              self.row(name="C",approved_amount_donor_currency=999,funding_status="Potential")]
        project=Doc(name="P",company="C",custom_project_currency="USD",custom_funding_sources=rows)
        self.m.recalculate_project_funding(project)
        self.assertEqual(project.custom_approved_funding_amount,300)
        self.assertEqual([r.approved_amount_project_currency for r in rows],[200,100,1998])
        self.assertEqual([r.contribution_percentage for r in rows],[66.6667,33.3333,0])
        rows[0].funding_status="Withdrawn"
        self.m.recalculate_project_funding(project)
        self.assertEqual(project.custom_approved_funding_amount,100)
        self.assertEqual([r.contribution_percentage for r in rows],[0,100,0])

    def test_last_source_removed_resets_total_but_preserves_legacy_project(self):
        project=Doc(company="C",custom_funding_sources=[],custom_approved_funding_amount=100)
        project.get_doc_before_save=lambda:None
        self.m.recalculate_project_funding(project)
        self.assertEqual(project.custom_approved_funding_amount,100)
        project.get_doc_before_save=lambda:Doc(custom_funding_sources=[self.row()])
        self.m.recalculate_project_funding(project)
        self.assertEqual(project.custom_approved_funding_amount,0)

    def test_missing_rate_rejected(self):
        project=Doc(company="C",custom_project_currency="USD",custom_funding_sources=[self.row(exchange_rate=0)])
        with self.assertRaises(Denied):
            self.m.recalculate_project_funding(project)


class PeriodStatusTests(Base):
    def test_direct_close_and_reopen_are_not_permitted(self):
        with patch.dict("sys.modules",{"frappe.model.document":mod("doc",Document=object)}):
            m=load("qorg.qorg.doctype.budget_period.budget_period","doctype/budget_period/budget_period.py")
        doc=m.BudgetPeriod()
        doc.get_doc_before_save=lambda:Doc(status="Open")
        doc.status="Closed"
        doc.flags={}
        with self.assertRaises(Denied):
            doc.validate_status_transition()
        doc.flags["qorg_period_transition"]=("Open","Closed")
        doc.validate_status_transition()
        doc.get_doc_before_save=lambda:Doc(status="Closed")
        doc.status="Open"
        with self.assertRaises(Denied):
            doc.validate_status_transition()
        doc.flags["qorg_period_transition"]=("Closed","Open")
        doc.validate_status_transition()


class CloseoutScopeTests(Base):
    def test_child_only_and_header_count_distinct(self):
        from types import SimpleNamespace
        with patch.dict("sys.modules", {
            FIN+"commitments":mod(FIN+"commitments",get_open_commitments=Mock()),
            FIN+"reconciliation":mod(FIN+"reconciliation",audit_financial_integrity=Mock()),
        }):
            m=load(FIN+"closeout","finance_budget_grants/closeout.py")
        parent=SimpleNamespace(has_field=lambda f:f=="project",fields=[Doc(fieldtype="Table",options="Invoice Item",fieldname="items")])
        child=SimpleNamespace(has_field=lambda f:f=="project",fields=[])
        self.f.get_meta.side_effect=lambda dt:parent if dt=="Invoice" else child
        self.f.get_all.side_effect=lambda doctype, **kw: ["A","B"] if doctype=="Invoice Item" else ["A","B"] if "name" in kw["filters"] else ["A"]
        self.assertEqual(m._project_count("Invoice","P",{"docstatus":1}),2)

    def test_no_project_scope_is_not_applicable(self):
        from types import SimpleNamespace
        with patch.dict("sys.modules", {
            FIN+"commitments":mod(FIN+"commitments",get_open_commitments=Mock()),
            FIN+"reconciliation":mod(FIN+"reconciliation",audit_financial_integrity=Mock()),
        }):
            m=load(FIN+"closeout","finance_budget_grants/closeout.py")
        self.f.get_meta.return_value=SimpleNamespace(has_field=lambda f:False,fields=[])
        self.assertIsNone(m._project_count("Invoice","P"))


class PaymentRateTests(Base):
    def test_pay_and_receive_follow_native_party_rate_and_are_idempotent(self):
        from qorg.tests.test_qorg143_finance_remediation import Row, Ledger, event
        with patch.dict("sys.modules", {PER+"source_reconciliation":mod(PER+"source_reconciliation",
            EPSILON=0.0001,bounded_key=lambda x:x,carry_lineage=Mock(),reverse_capacity=Mock())}):
            m=load(PER+"settlement_v2","finance_period_control/settlement_v2.py")
        from types import SimpleNamespace
        invoice=SimpleNamespace(name="PI",items=[Row(name="R",base_net_amount=100)])
        for kind, expected in (("Pay",30),("Receive",20)):
            ledger=Ledger(name="L",entries=[event("ORIGINAL")])
            self.f.get_all.return_value=["L"]
            self.f.get_doc.side_effect=lambda dt,n,**kw:ledger if dt=="Commitment Ledger" else invoice
            doc=Row(name="PE",company="C",posting_date="2026-01-01",payment_type=kind,source_exchange_rate=2,target_exchange_rate=3,
                references=[Row(name="REF",reference_doctype="Purchase Invoice",reference_name="PI",allocated_amount=10)])
            m.payment_submit(doc);m.payment_submit(doc)
            self.assertEqual(len(ledger.entries),2)
            self.assertEqual(ledger.entries[-1].base_amount,expected)
            self.assertEqual(ledger.entries[-1].commitment_effect,"Information Only")
