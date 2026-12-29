"""Focused source-level procurement coverage tests, not a live Frappe site."""
import sys
import unittest
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_remediation import fake_frappe, load
from qorg.tests.test_qorg143_finance_remediation import Row, Ledger, event, mod

F="qorg.qorg.finance_period_control."
G="qorg.qorg.finance_budget_grants."


def candidate(key, amount, kind="Ordered", po="POI", receipt=None, line="B", project="P", period="P1", **kw):
    return {"key":(key,key),"ledger":key,"period":period,"kind":kind,
            "po":po,"receipt":receipt,"company":"C","line":line,"project":project,
            "date":"2026-01-01","amount":amount,**kw}


def pool(amount,receipt="PR1",po="POI",line="B",project="P",**kw):
    return {"receipt":receipt,"po":po,"company":"C","line":line,"project":project,
            "date":"2026-01-02","amount":amount,**kw}


class ReceiptCoverageTests(unittest.TestCase):
    def setUp(self):
        self.fr,self.utils=fake_frappe()
        self.fr.get_all=Mock(return_value=[])
        self.fr.get_doc=Mock()
        self.fr.get_cached_value=Mock(return_value="USD")
        self.fr.get_meta=Mock(return_value=Row(has_field=lambda f:False))
        self.fr._dict=Row
        ctx=patch.dict(sys.modules,{"frappe":self.fr,"frappe.utils":self.utils})
        ctx.start();self.addCleanup(ctx.stop)
        self.sr=load(F+"source_reconciliation","finance_period_control/source_reconciliation.py")
        self.m=load(F+"receipt_coverage","finance_period_control/receipt_coverage.py")

    def test_receipt_mixin_preserves_item_reference_and_explicit_native_reference(self):
        module=load(F+"receipt_gl","finance_period_control/receipt_gl.py")
        class Native:
            name="PR"
            def get_gl_dict(self,args,account_currency=None,item=None):
                return args
        class Extended(module.PurchaseReceiptGLReferenceMixin,Native):
            pass
        doc=Extended()
        item=Row(doctype="Purchase Receipt Item",name="PRI",parent="PR",budget_line="B")
        args={"account":"Stock"}
        self.assertEqual(doc.get_gl_dict(args,item=item)["voucher_detail_no"],"PRI")
        self.assertNotIn("voucher_detail_no",args)
        self.assertEqual(doc.get_gl_dict({"voucher_detail_no":"EXPLICIT"},item=item)["voucher_detail_no"],"EXPLICIT")
        self.assertNotIn("voucher_detail_no",doc.get_gl_dict(args))
        item.parent="OTHER"
        self.assertNotIn("voucher_detail_no",doc.get_gl_dict(args,item=item))

    def test_partial_receipt_then_partial_invoice_does_not_open_second_commitment(self):
        self.assertEqual(self.m.allocate_receipts([pool(60)],[candidate("PO",100)]),{("PO","P1"):60})
        events=[candidate("PO",70),candidate("PI",30,"Invoiced",receipt="PR1")]
        self.assertEqual(self.m.allocate_receipts([pool(60)],events),{("PI","P1"):30,("PO","P1"):30})
        # 40 remains open in both cases.

    def test_returns_reduce_coverage_and_cancelled_receipt_no_pool(self):
        c=[candidate("PO",100)]
        self.assertEqual(self.m.allocate_receipts([pool(40)],c),{("PO","P1"):40})
        self.assertEqual(self.m.allocate_receipts([],c),{})
        self.assertEqual(self.m.allocate_receipts([pool(-10)],c),{})

    def test_multiple_receipts_never_overconsume_same_event(self):
        self.assertEqual(sum(self.m.allocate_receipts(
            [pool(60),pool(60,receipt="PR2")],[candidate("PO",100)]).values()),100)

    def test_do_not_consume_unrelated_line_project_or_explicit_other_receipt(self):
        events=[candidate("OTHER",100,po="OTHER"),candidate("LINE",100,line="OTHER"),
                candidate("PROJECT",100,project="OTHER"),
                candidate("PI",100,"Invoiced",receipt="OTHER")]
        self.assertEqual(self.m.allocate_receipts([pool(100)],events),{})

    def test_standalone_receipt_matches_only_explicit_invoice(self):
        events=[candidate("PI",30,"Invoiced",po=None,receipt="PR1"),
                candidate("OTHER",100,"Invoiced",po=None,receipt="OTHER")]
        self.assertEqual(self.m.allocate_receipts([pool(50,po=None)],events),{("PI","P1"):30})

    def test_mixed_donor_without_gl_dimension_not_guessed(self):
        events=[candidate("A",30,donor="D1"),candidate("B",50,donor="D2")]
        self.assertEqual(self.m.allocate_receipts([pool(50)],events),{})
        self.assertEqual(self.m.allocate_receipts([pool(50,donor="D1")],events),{("A","P1"):30})

    def test_carried_event_only_active_period_covered(self):
        e=event("OR",stage="Ordered",amount=100,reference_doctype="Purchase Order",source_row="POI")
        out=event("OUT",stage="Ordered",amount=100,direction="Decrease",reverses_event_key="OR",carry_forward_key="K")
        incoming=event("IN",stage="Ordered",amount=100,carry_forward_key="K",carry_forward_from="P1",commitment_period="P2")
        ledger=Ledger(name="L",company="C",budget_line="BL",project="P",entries=[e,out,incoming])
        cs=self.m._candidates([ledger])
        self.assertEqual([(c["period"],c["amount"]) for c in cs],[("P2",100)])

    def test_eligible_gl_return_nets_original_receipt_not_other_receipt(self):
        receipt=Row(name="PR1",parent="PR",purchase_order_item="POI",purchase_receipt_item=None)
        returned=Row(name="RET1",parent="RET",purchase_order_item=None,purchase_receipt_item="PR1")
        def get_all(dt,**kw):
            f=kw["filters"]
            if dt=="Purchase Receipt Item":
                return [returned] if "purchase_receipt_item" in f else [receipt]
            if dt=="Purchase Receipt":
                return [Row(name="RET",is_return=1,return_against="PR",posting_date="2026-01-03")] if f.get("is_return") else [Row(name="PR",is_return=0,posting_date="2026-01-02")]
            if dt=="GL Entry":
                return [Row(name="G1",voucher_no="PR",voucher_detail_no="PR1",account="Stock",budget_line="B",project="P",debit=60,credit=0,posting_date="2026-01-02"),
                        Row(name="G2",voucher_no="RET",voucher_detail_no="RET1",account="Stock",budget_line="B",project="P",debit=0,credit=20,posting_date="2026-01-03"),
                        Row(name="G3",voucher_no="PR",voucher_detail_no=None,account="Stock",budget_line="B",project="P",debit=50,credit=0,posting_date="2026-01-02")]
            return []
        self.fr.get_all.side_effect=get_all
        with patch.dict(sys.modules,{F+"gl_matching_v2":mod("match",_eligible=lambda *a:True)}):
            pools=self.m._pools("C",[candidate("PO",100)])
        self.assertEqual(len(pools),1)
        self.assertEqual(pools[0]["amount"],40)

    def test_canonical_snapshot_and_period_use_same_coverage(self):
        self.fr.get_all.return_value=["L"]
        ledger=Ledger(name="L",company="C",project="P",budget_line="BL",currency="USD",
            entries=[event("O",stage="Ordered",amount=100,reference_doctype="Purchase Order")])
        self.fr.get_doc.side_effect=lambda dt,name:ledger if dt=="Commitment Ledger" else Row(currency="USD")
        self.fr.db.sql.return_value=[(100,)]
        with patch.dict(sys.modules,{F+"receipt_coverage":mod("coverage",receipt_coverage=lambda ledgers:{("L","P1"):60})}):
            snap=load(G+"commitments","finance_budget_grants/commitments.py").commitment_snapshot(budget_line="BL",company="C",currency="USD")
            periods=load(F+"period_balances","finance_period_control/period_balances.py")
            self.assertEqual(periods.open_commitment_for_period("BL","P1","C"),40)
        self.assertEqual(snap["raw_open_commitment"],100)
        self.assertEqual(snap["open_commitment"],40)
        self.assertEqual(snap["receipt_gl_coverage"],60)
