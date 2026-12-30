"""Batch 3: execute actual QOrg code with explicit fake Frappe and SQLite adapters.
Not an ERPNext/HRMS site test.
"""
import sqlite3
import sys
import unittest
from types import ModuleType
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_remediation import fake_frappe, load, Record

F="qorg.qorg.finance_period_control."
G="qorg.qorg.finance_budget_grants."

def mod(name, **kwargs):
    m=ModuleType(name);m.__dict__.update(kwargs);return m

class Row(Record):
    def __setattr__(self,key,value):self[key]=value
    def set(self,key,value):self[key]=value
    def as_dict(self):return dict(self)

class Ledger(Row):
    def append(self,field,value):
        row=Row(value)
        self[field].append(row)
        return row
    def save(self,**kwargs):self["saves"]=self.get("saves",0)+1

def event(key, stage="Invoiced", amount=100, direction="Increase", **kwargs):
    return Row(dict(event_key=key,stage=stage,amount=amount,base_amount=amount,company_currency="USD",
        direction=direction, reference_doctype="Purchase Invoice",reference_name="PI",source_row="R",
        project="P",budget_line="BL",commitment_period="P1",origin_period="P1",control_policy="Stop",
        commitment_effect="Increase Open Commitment" if direction=="Increase" else "Decrease Open Commitment")|kwargs)

class FinanceTests(unittest.TestCase):
    def setUp(self):
        self.fr,self.utils=fake_frappe()
        self.utils.now_datetime=lambda:"2026-06-15 12:00:00"
        self.fr._=lambda x:x
        self.fr.throw=Mock(side_effect=ValueError)
        self.fr._dict=Row
        self.fr.get_all=Mock(return_value=[])
        self.fr.get_doc=Mock()
        self.fr.get_cached_value=Mock(return_value="USD")
        self.fr.get_meta=Mock(return_value=Row(has_field=lambda f:True))
        self.fr.msgprint=Mock()
        self.fr.whitelist=lambda *a,**kw: lambda f:f
        self.fr.flags=Row(in_migrate=False)
        self.effective=Mock(return_value=1)
        self.ctx=patch.dict(sys.modules,{
            "frappe":self.fr,"frappe.utils":self.utils,
            "qorg.qorg.enterprise_foundation.effective_settings":mod("effective",get_company_effective_setting=self.effective),
            "qorg.qorg.procurement_contracting.material_request":mod("mr",apply_procurement_policy=Mock(),is_extended_procurement_enabled=lambda doc:False),
        })
        self.ctx.start();self.addCleanup(self.ctx.stop)
        self.sr=load(F+"source_reconciliation","finance_period_control/source_reconciliation.py")
        self.amt=load(F+"amount_policy","finance_period_control/amount_policy.py")
        self.bridge=load(F+"distribution_bridge","finance_period_control/distribution_bridge.py")
        self.routing=load(F+"routing_v2","finance_period_control/routing_v2.py")

    def test_standard_purchase_order_no_budget_no_ledger(self):
        self.routing.append_distributed=Mock()
        doc=Row(doctype="Purchase Order",company="C",items=[Row(name="R")],meta=Row(has_field=lambda f:False))
        self.routing.purchase_order_submit(doc)
        self.routing.append_distributed.assert_not_called()

    def test_standard_routes_do_not_require_extended_procurement(self):
        route=load(F+"procurement_route","finance_period_control/procurement_route.py")
        route.validate_purchase_order(Row(doctype="Purchase Order"))
        route.validate_purchase_invoice(Row(doctype="Purchase Invoice"))
        self.fr.throw.assert_not_called()

    def test_tracked_direct_order_without_process(self):
        self.routing.append_distributed=Mock()
        self.routing.split_snapshot=Mock(return_value=[{"target":None,"snapshot":{"base_amount":100}}])
        self.routing._release_upstream=Mock()
        row=Row(name="R",budget_line="BL",project="P")
        doc=Row(doctype="Purchase Order",company="C",items=[row],meta=Row(has_field=lambda f:False))
        self.routing.purchase_order_submit(doc)
        self.routing.append_distributed.assert_called_once()
        self.routing._release_upstream.assert_called_once_with(doc,row,100,("P","BL"))

    def test_upstream_dynamic_link_uses_document_type_not_child(self):
        receipt=Row(doctype="Purchase Receipt",name="PR")
        row=Row(name="PRI", purchase_order="PO", purchase_order_item="POI")
        kind, upstream_row, stage=self.routing.upstream(receipt,row)
        self.assertEqual((kind,upstream_row,stage),("Purchase Order","POI",None))
        self.assertEqual(self.sr.upstream_document(receipt,row,kind,upstream_row),("Purchase Order","PO"))
        self.assertEqual(self.sr.upstream_document(receipt,row,"Purchase Order Item","POI"),("Purchase Order","PO"))
        self.assertEqual(self.sr.upstream_document(receipt,row,None,None),(None,None))
        self.assertEqual(self.routing.upstream(Row(doctype="Purchase Invoice"),Row(pr_detail="PRI",purchase_receipt="PR")),
                         ("Purchase Receipt","PRI",None))
        self.assertEqual(self.routing.upstream(Row(doctype="Purchase Order"),Row()),(None,None,None))
        self.fr.db.get_value.return_value="PO"
        self.assertEqual(self.sr.upstream_document(receipt,Row(purchase_order_item="POI"),"Purchase Order","POI"),("Purchase Order","PO"))
        self.fr.db.get_value.assert_called_with("Purchase Order Item","POI","parent")

    def test_payment_information_uses_invoice_parent_dynamic_link(self):
        settlement=load(F+"settlement_v2","finance_period_control/settlement_v2.py")
        original=event("E",reference_name="PI",source_row="R",amount=50)
        ledger=Ledger(name="L",entries=[original])
        invoice=Row(name="PI",items=[Row(name="R",base_net_amount=50)])
        self.fr.get_all.return_value=["L"]
        self.fr.get_doc.side_effect=lambda dt,n,**kw: invoice if dt=="Purchase Invoice" else ledger
        # dict.items is a method in the source fixture; expose the DocType list.
        class Invoice(Row):
            @property
            def items(self): return self["items"]
        invoice=Invoice(invoice)
        payment=Row(name="PAY",doctype="Payment Entry",company="C",posting_date="2026-06-01",
                    payment_type="Pay",target_exchange_rate=1,
                    references=[Row(name="REF",reference_doctype="Purchase Invoice",reference_name="PI",allocated_amount=25)])
        settlement.payment_submit(payment)
        settlement.payment_submit(payment)
        self.assertEqual(len(ledger.entries),2)
        paid=ledger.entries[1]
        self.assertEqual((paid.source_parent_doctype,paid.source_parent_name,paid.source_parent_row),
                         ("Purchase Invoice","PI","R"))
        self.assertEqual(paid.commitment_effect,"Information Only")

    def test_conversion_caps_at_open_balance(self):
        original=event("E",stage="Requested",amount=50,reference_doctype="Material Request")
        ledger=Ledger(name="L",entries=[original])
        self.routing.upstream_candidates=lambda *a:iter([(ledger,original)])
        plan=self.routing.conversion_plan(Row(doctype="Purchase Order",name="PO"),Row(name="R"),70)
        self.assertEqual(plan[0][2],50)

    def test_shared_plan_reservation_avoids_double_release(self):
        original=event("E",stage="Requested",amount=100,reference_doctype="Material Request")
        ledger=Ledger(name="L",entries=[original])
        self.routing.upstream_candidates=lambda *a:iter([(ledger,original)])
        reserved={}
        self.assertEqual(self.routing.conversion_plan(Row(doctype="Purchase Order",name="PO"),Row(name="A"),70,reserved)[0][2],70)
        self.assertEqual(self.routing.conversion_plan(Row(doctype="Purchase Order",name="PO"),Row(name="B"),70,reserved)[0][2],30)

    def test_conversion_uses_correct_dimension(self):
        a=event("A",amount=80,budget_line="OTHER")
        b=event("B",amount=50)
        ledger=Ledger(name="L",entries=[a,b])
        self.routing.upstream_candidates=lambda *args:iter([(ledger,a),(ledger,b)])
        plan=self.routing.conversion_plan(Row(name="PO",doctype="Purchase Order"),Row(name="R"),70,dimension=("P","BL"))
        self.assertEqual([(e.event_key,amount) for _,e,amount in plan],[("B",50)])

    def test_carried_source_keeps_lineage_and_new_period(self):
        old=event("OLD",stage="Ordered",amount=100)
        out=event("OUT",stage="Ordered",direction="Decrease",amount=100,reverses_event_key="OLD",carry_forward_key="K")
        incoming=event("IN",stage="Ordered",amount=100,commitment_period="P2",carry_forward_key="K",carry_forward_from="P1")
        ledger=Ledger(name="L",entries=[old,out,incoming])
        self.assertEqual([e.event_key for e in self.sr.carry_lineage(ledger,old)],["OLD","IN"])
        self.assertEqual(self.sr.reverse_capacity(ledger,old),0)
        self.assertEqual(self.sr.reverse_capacity(ledger,incoming),100)

    def test_receipt_only_ledger_is_not_open_commitment(self):
        m=load(G+"commitments","finance_budget_grants/commitments.py")
        self.fr.get_all.return_value=["L"]
        ledger=Ledger(name="L",company="C",project="P",budget_line="BL",currency="USD",entries=[event("R",stage="Received",commitment_effect="Information Only")])
        self.fr.get_doc.side_effect=lambda dt,name:ledger if dt=="Commitment Ledger" else Row(currency="USD")
        self.assertEqual(m.commitment_snapshot(project="P")["open_commitment"],0)

    def test_retry_does_not_convert_twice(self):
        original=event("E",stage="Requested",amount=100)
        reduction=event("D",stage="Requested",amount=50,direction="Decrease",reference_doctype="Purchase Order",reference_name="PO",source_row="R",reverses_event_key="E")
        ledger=Ledger(name="L",entries=[original,reduction])
        self.routing.upstream_candidates=lambda *a:iter([(ledger,original)])
        self.assertEqual(self.routing.conversion_plan(Row(doctype="Purchase Order",name="PO"),Row(name="R"),50),[])

    def test_reversal_of_reversal_restores_capacity(self):
        original=event("E",amount=100)
        reduction=event("D",amount=70,direction="Decrease",reverses_event_key="E")
        cancel=event("C",amount=70,reverses_event_key="D")
        self.assertEqual(self.sr.reverse_capacity(Ledger(entries=[original,reduction,cancel]),original),100)

    def test_key_length_and_determinism(self):
        key=self.sr.bounded_key("long"*100)
        self.assertLessEqual(len(key),140)
        self.assertEqual(key,self.sr.bounded_key("long"*100))
        self.assertNotEqual(key,self.sr.bounded_key("long"*101))

    def test_mr_estimated_amount_recognized(self):
        self.fr.db.get_value.return_value=Row()
        doc=Row(doctype="Material Request",company="C",currency="USD",items=[])
        row=Row(custom_estimated_amount=120,qty=2)
        self.assertEqual(self.amt.calculate_row_amount(doc,row,"BL")["base_amount"],120)

    def test_no_double_conversion_of_explicit_zero(self):
        self.fr.db.get_value.return_value=Row()
        doc=Row(doctype="Purchase Order",company="C",currency="USD",conversion_rate=2,items=[])
        row=Row(base_net_amount=0,amount=30)
        self.assertEqual(self.amt.calculate_row_amount(doc,row,"BL")["base_amount"],0)

    def test_distribution_proxy_has_actual_target(self):
        target=Row(name="D1",project="P2",budget_line="B2",funding_agreement="FA",donor="DON",allocated_amount=100,base_amount=100)
        snapshot={"base_amount":100,"company_currency":"USD"}
        self.bridge.split_snapshot=lambda *a:[{"target":target,"snapshot":snapshot}]
        self.bridge._process_for_mr=lambda *a:None
        self.bridge._process_for_po=lambda *a:None
        self.fr.db.get_value.return_value=None
        ledger=Ledger(name="L",entries=[],is_new=lambda:True)
        self.fr.new_doc=Mock(return_value=ledger)
        self.bridge._append=Mock(return_value=Row())
        doc=Row(doctype="Purchase Order",company="C",name="PO",currency="USD")
        row=Row(name="R",project="P1",budget_line="B1")
        self.bridge.append_distributed("Ordered",doc,row,"Increase","Increase Open Commitment","test")
        proxy=self.bridge._append.call_args.args[3]
        self.assertEqual((proxy.name,proxy.project,proxy.budget_line),("R","P2","B2"))
        self.assertEqual(ledger.project,"P2")

    def test_manual_release_keeps_historical_period_and_is_idempotent(self):
        lifecycle=load(F+"commitment_lifecycle","finance_period_control/commitment_lifecycle.py")
        ledger=Ledger(name="L",open_commitment=100,lifecycle_status="Active",entries=[event("I",amount=100)],check_permission=lambda p:None)
        self.fr.get_doc.return_value=ledger
        lifecycle.release_commitment("L",100,"Purchase Invoice","PI",reverses_event_key="I")
        ledger.open_commitment=0
        lifecycle.release_commitment("L",100,"Purchase Invoice","PI",reverses_event_key="I")
        self.assertEqual(len(ledger.entries),2)
        self.assertEqual(ledger.entries[-1].commitment_period,"P1")
        self.assertEqual(self.sr.rebuild_open_commitment(ledger),0)

    def test_standard_budget_preview_uses_company_currency(self):
        m=load(F+"budget_sync","finance_period_control/budget_sync.py")
        self.fr.db.get_value.return_value="C"
        self.fr.db.sql.return_value=[Row(budget_line="BL",account="EXP",allocation_currency="EUR",amount=100)]
        self.fr.get_doc.return_value=Row(currency="EUR",base_currency="USD",exchange_rate=1.2)
        company,rows,_=m.collect_project_budget("P","2026")
        self.assertEqual(company,"C")
        self.assertEqual(rows,[{"account":"EXP","budget_amount":120}])

    def test_currency_basis_converts_allocation(self):
        m=load(F+"currency_basis","finance_period_control/currency_basis.py")
        line=Row(currency="EUR",base_currency="USD",exchange_rate=1.2,period_allocations=[Row(budget_period="P1",allocated_amount=100,currency="EUR")])
        self.assertAlmostEqual(m.period_allocation_base(line,"P1","USD"),120)
        line.exchange_rate=0
        with self.assertRaises(ValueError):m.period_allocation_base(line,"P1","USD")

    def actual_module(self):
        m=load(F+"actuals","finance_period_control/actuals.py")
        self.selection=Mock(return_value={"enabled":False,"mode":"Extend Recognition Basis","basis_clause":m.account_clause("Expense Only"),"included":[],"excluded":[]})
        sys.modules[F+"account_policy"]=mod("account_policy",account_selection=self.selection,recognition_windows=lambda c,a,b,basis:[(a,b)])
        return m

    def test_actual_sql_executes_against_real_local_sqlite(self):
        m=self.actual_module()
        conn=sqlite3.connect(":memory:");self.addCleanup(conn.close)
        conn.executescript("""
        create table `tabGL Entry` (account text,debit real,credit real,is_cancelled int,docstatus int,company text,budget_line text,posting_date text);
        create table `tabAccount` (name text,root_type text,account_type text);
        insert into `tabAccount` values ('EXP','Expense',''),('BANK','Asset','Bank'),('ASSET','Asset','Fixed Asset');
        insert into `tabGL Entry` values ('EXP',100,0,0,1,'C','BL','2026-01-01'),('BANK',0,100,0,1,'C','BL','2026-01-01'),('EXP',50,0,1,1,'C','BL','2026-01-01'),('EXP',70,0,0,1,'C','OTHER','2026-01-01'),('EXP',0,20,0,1,'C','BL','2026-01-02');
        """)
        self.fr.db.sql.side_effect=lambda sql,params:conn.execute(sql.replace("%s","?"),params).fetchall()
        self.assertEqual(m.actual_for_line("C","BL","2026-01-01","2026-01-31","Expense Only"),80)

    def test_gl_requires_budget_line_and_recognition_policy(self):
        self.actual_module()
        gl=load(F+"gl_matching_v2","finance_period_control/gl_matching_v2.py")
        self.fr.db.get_value.side_effect=lambda dt,*a,**k:"Asset Acquisition" if dt=="Budget Line" else Row(root_type="Asset",account_type="Bank")
        original=event("I")
        row=Row(account="BANK",budget_line=None)
        self.assertFalse(gl._eligible(row,original,"C","2026-01-31"))
        row.budget_line="BL"
        self.assertFalse(gl._eligible(row,original,"C","2026-01-31"))
        self.selection.return_value={"enabled":True,"mode":"Replace Recognition Basis","included":["BANK"],"excluded":[]}
        self.assertTrue(gl._eligible(row,original,"C","2026-01-31"))
        self.selection.return_value["excluded"]=["BANK"]
        self.assertFalse(gl._eligible(row,original,"C","2026-01-31"))

    def test_gl_amount_consumed_once_across_multiple_ledgers(self):
        self.actual_module()
        gl=load(F+"gl_matching_v2","finance_period_control/gl_matching_v2.py")
        sys.modules[F+"cross_period"]=mod("cross_period",resolve_event_period=lambda *args:None)
        one=Ledger(name="A",entries=[event("A",amount=60)])
        two=Ledger(name="B",entries=[event("B",amount=80)])
        ledgers={"A":one,"B":two}
        self.fr.get_all.return_value=["A","B"]
        self.fr.get_doc.side_effect=lambda dt,n:ledgers[n]
        gl._gl_rows=lambda doc:[Row(name="GL1",posting_date="2026-06-01",debit=100,credit=0,account="EXP",budget_line="BL",voucher_detail_no="R")]
        gl._eligible=lambda *args:True
        gl._consumed=lambda n:sum(e.get("matched_base_amount") or 0 for ledger in ledgers.values() for e in ledger.entries if e.get("gl_entry")==n)
        doc=Row(name="PI",doctype="Purchase Invoice",company="C")
        gl.reconcile(doc);gl.reconcile(doc)
        self.assertEqual(gl._consumed("GL1"),100)
        self.assertEqual(self.sr.rebuild_open_commitment(one),0)
        self.assertEqual(self.sr.rebuild_open_commitment(two),40)
        self.assertEqual(len(one.entries),2)
        self.assertEqual(len(two.entries),2)

    def test_invoice_matches_net_eligible_recognition_not_gross_debit(self):
        self.actual_module()
        gl=load(F+"gl_matching_v2","finance_period_control/gl_matching_v2.py")
        sys.modules[F+"cross_period"]=mod("cross_period",resolve_event_period=lambda *args:None)
        ledger=Ledger(name="A",entries=[event("A",amount=100)])
        self.fr.get_all.return_value=["A"]
        self.fr.get_doc.return_value=ledger
        gl._gl_rows=lambda doc:[
            Row(name="GL1",posting_date="2026-06-01",debit=100,credit=0,account="EXP",budget_line="BL",voucher_detail_no="R"),
            Row(name="GL2",posting_date="2026-06-01",debit=0,credit=40,account="EXP",budget_line="BL",voucher_detail_no="R")]
        gl._eligible=lambda *args:True
        gl._consumed=lambda n:sum(e.get("matched_base_amount") or 0 for e in ledger.entries if e.get("gl_entry")==n)
        doc=Row(name="PI",doctype="Purchase Invoice",company="C")
        gl.reconcile(doc);gl.reconcile(doc)
        self.assertEqual(gl._consumed("GL1"),60)
        self.assertEqual(self.sr.rebuild_open_commitment(ledger),40)

    def test_controlled_header_project_does_not_require_line_on_tax_rows(self):
        gs="qorg.qorg.project_management.grant_settings"
        check=Mock()
        sys.modules[gs]=mod("grant_settings",validate_controlled_budget_line=check,
            grant_settings=lambda c:Row(enabled=1,require_funding_agreement=0),validate_funding_agreement=Mock())
        services=load(G+"services","finance_budget_grants/services.py")
        services.settings=lambda:{"eligibility":0}
        self.fr.db.get_value.return_value=Row(project="P",status="Approved")
        detail=Row(name="I",budget_line="BL",meta=Row(has_field=lambda f:f=="budget_line"))
        tax=Row(name="T",meta=Row(has_field=lambda f:False))
        doc=Row(doctype="Purchase Invoice",company="C",project="P",items=[detail],taxes=[tax],
                meta=Row(fields=[Row(fieldtype="Table",fieldname="items"),Row(fieldtype="Table",fieldname="taxes")]))
        services.validate_accounting_document(doc)
        check.assert_called_once_with("BL","C","P","Accounting")

    def test_budget_line_default_policy_and_existing_line(self):
        gs="qorg.qorg.project_management.grant_settings"
        cfg=Row(enabled=1,agreement_behavior="Explicit Only")
        resolve=Mock(return_value="A")
        sys.modules[gs]=mod("grant_settings",validate_controlled_budget_line=Mock(),
            grant_settings=lambda c:cfg,resolve_funding_agreement=resolve)
        services=load(G+"services","finance_budget_grants/services.py")
        source=Row(name="R",donor="D",funding_agreement="A",cost_category="Direct Cost",
                   flexibility_percent=10,allow_budget_transfer=1)
        services._select_source=Mock(return_value=source)
        project=Row(name="P",company="C",expected_start_date="2026-06-01")
        self.assertEqual(services._budget_line_finance_defaults(project),{})
        services._select_source.assert_not_called()
        resolve.assert_not_called()
        self.assertEqual(services._budget_line_finance_defaults(project,"A")["funding_agreement"],"A")
        cfg.agreement_behavior="Use Sole Eligible Agreement"
        self.assertEqual(services._budget_line_finance_defaults(project,allow_automatic=False),{})
        self.assertEqual(services._budget_line_finance_defaults(project)["funding_agreement"],"A")
        resolve.assert_called_once_with("C","P","2026-06-01")
        cfg.enabled=0
        self.assertEqual(services._budget_line_finance_defaults(project)["funding_agreement"],"A")

    def test_budget_line_default_rpc_requires_project_read_permission(self):
        gs="qorg.qorg.project_management.grant_settings"
        sys.modules[gs]=mod("grant_settings",validate_controlled_budget_line=Mock(),grant_settings=Mock(),resolve_funding_agreement=Mock())
        services=load(G+"services","finance_budget_grants/services.py")
        self.fr.get_doc.return_value=Row(check_permission=Mock(side_effect=ValueError))
        services._budget_line_finance_defaults=Mock()
        with self.assertRaises(ValueError):
            services.get_budget_line_finance_defaults("P")
        services._budget_line_finance_defaults.assert_not_called()

    def test_new_procurement_checks_grant_window_but_settlement_does_not(self):
        gs="qorg.qorg.project_management.grant_settings"
        check=Mock(return_value=Row(name="A",status="Active"))
        sys.modules[gs]=mod("grant_settings",validate_controlled_budget_line=Mock(),
            grant_settings=lambda c:Row(enabled=1,require_funding_agreement=1),validate_funding_agreement=check)
        services=load(G+"services","finance_budget_grants/services.py")
        services.settings=lambda:{"eligibility":1}
        self.fr.db.get_value.return_value=Row(project="P",status="Approved",funding_agreement="A")
        row=Row(name="I",budget_line="BL",meta=Row(has_field=lambda f:f=="budget_line"))
        doc=Row(doctype="Purchase Order",company="C",project="P",transaction_date="2026-06-01",
            items=[row],meta=Row(fields=[Row(fieldtype="Table",fieldname="items")]))
        services.validate_accounting_document(doc)
        check.assert_called_once_with("A","C","P","2026-06-01",new_commitment=True,enforce_eligibility=True)
        check.reset_mock()
        doc.doctype="Purchase Invoice"
        check.return_value=Row(name="A",status="Closing")
        services.validate_accounting_document(doc)
        check.assert_called_once_with("A","C","P",None,new_commitment=False,enforce_eligibility=False)
        check.reset_mock()
        doc.is_return=1
        services.validate_accounting_document(doc)
        check.assert_not_called()

    def test_cancel_invoice_reverses_gl_match_and_original(self):
        m=load(F+"settlement_v2","finance_period_control/settlement_v2.py")
        original=event("I",amount=100)
        match=event("GL",amount=100,direction="Decrease",reference_doctype="GL Entry",reference_name="GL1",source_parent_doctype="Purchase Invoice",source_parent_name="PI",reverses_event_key="I",gl_entry="GL1",matched_base_amount=100)
        ledger=Ledger(name="L",entries=[original,match])
        self.fr.get_all.return_value=["L"];self.fr.get_doc.return_value=ledger
        doc=Row(name="PI",doctype="Purchase Invoice",company="C",posting_date="2026-06-01")
        m.cancel_source(doc);m.cancel_source(doc)
        self.assertEqual(len(ledger.entries),4)
        self.assertEqual(self.sr.rebuild_open_commitment(ledger),0)
        self.assertEqual(ledger.entries[-1].gl_entry,"GL1")

    def test_snapshot_includes_active_draft_and_pending_invoice(self):
        m=load(G+"commitments","finance_budget_grants/commitments.py")
        self.fr.get_all.side_effect=lambda dt,**kw:["L"] if dt=="Commitment Ledger" else []
        ledger=Ledger(name="L",company="C",project="P",budget_line="BL",currency="USD",entries=[event("I",amount=100),event("GL",amount=40,direction="Decrease")])
        self.fr.get_doc.side_effect=lambda doctype,name:ledger if doctype=="Commitment Ledger" else Row(currency="USD")
        result=m.commitment_snapshot(project="P")
        self.assertEqual(result["open_commitment"],60)
        self.assertEqual(self.fr.get_all.call_args_list[0].kwargs["filters"]["docstatus"],["<",2])

    def test_submit_checks_incremental_amount_and_locks(self):
        self.actual_module()
        sys.modules[F+"period_balances"]=mod("period_balances",open_commitment_for_period=Mock())
        period=Row(name="P1",allow_commitments=1,allow_actuals=1)
        sys.modules[F+"service"]=mod("service",resolve_budget_period=lambda *a,**k:(period,"Test"))
        policy=load(F+"policy_v2","finance_period_control/policy_v2.py")
        policy.policy=lambda *a:"Stop"
        policy.evaluate=Mock()
        self.bridge.split_snapshot=lambda *a:[{"target":None,"snapshot":{"base_amount":100}}]
        self.routing.conversion_plan=lambda *a,**kw:[(None,event("E"),70)]
        self.fr.db.get_value.side_effect=lambda dt,*a,**k:"C" if dt=="Project" else Row(project="P",is_group=0,status="Approved") if k.get("as_dict") else "P"
        doc=Row(doctype="Purchase Order",company="C",name="PO",docstatus=1,items=[Row(name="R",budget_line="BL",project="P")])
        policy.validate_document(doc)
        self.assertEqual(policy.evaluate.call_args.args[4],30)
        self.assertTrue(any(c.kwargs.get("for_update") for c in self.fr.db.get_value.call_args_list))
        for field,value in (("is_group",1),("status","Draft")):
            data=Row(project="P",is_group=0,status="Approved")
            data[field]=value
            self.fr.db.get_value.side_effect=lambda dt,*a,**k:"C" if dt=="Project" else data
            with self.assertRaises(ValueError):
                policy.validate_document(doc)
        # Returns/cancellations are not treated as new commitments.
        doc.is_return=1
        doc["is_return"]=1
        policy.validate_document(doc)

if __name__=="__main__":unittest.main()
