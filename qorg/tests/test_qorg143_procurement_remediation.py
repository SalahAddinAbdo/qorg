"""Batch 5: isolated source-code regressions; these do not run a Frappe site."""
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock
import sys

from qorg.tests.test_qorg143_security_remediation import Base, Doc, Denied, mod
from qorg.tests.test_qorg143_remediation import Record, load
from qorg.qorg.procurement_contracting.bid_versions import effective_submissions
from qorg.qorg.procurement_contracting.decimal_utils import decimal, require_exact_hundred
from qorg.qorg.procurement_contracting.exceptions import EvaluationError


def bid(name, supplier="S1", status="Submitted", docstatus=1, previous=None):
    return Record(name=name, supplier=supplier, submission_status=status,
                  docstatus=docstatus, supersedes_submission=previous)


class BidHistoryTests(unittest.TestCase):
    def test_draft_revision_does_not_replace_submitted(self):
        self.assertEqual(effective_submissions([bid("A"),bid("B",docstatus=0,previous="A")])[0].name,"A")

    def test_submitted_revision_replaces_prior(self):
        self.assertEqual(effective_submissions([bid("A"),bid("B",previous="A")])[0].name,"B")

    def test_latest_withdrawn_does_not_revive_old_bid(self):
        self.assertEqual(effective_submissions([bid("A"),bid("B",status="Withdrawn",previous="A")]),[])

    def test_unrelated_supplier_revision_refused(self):
        with self.assertRaises(ValueError):
            effective_submissions([bid("A"),bid("B","S2",previous="A")])

    def test_multiple_roots_refused(self):
        with self.assertRaises(ValueError):
            effective_submissions([bid("A"),bid("B")])

    def test_parallel_submitted_revisions_refused(self):
        with self.assertRaises(ValueError):
            effective_submissions([bid("A"),bid("B",previous="A"),bid("C",previous="A")])

    def test_cycle_refused(self):
        with self.assertRaises(ValueError):
            effective_submissions([bid("A",previous="B"),bid("B",previous="A")])

    def test_late_bids_not_ranked(self):
        self.assertEqual(effective_submissions([bid("A",status="Late")]),[])

    def test_legacy_draft_submitted_requires_review(self):
        with self.assertRaises(ValueError):
            effective_submissions([bid("A",status="Draft")])


class EvaluationTests(Base):
    def setUp(self):
        super().setUp()
        self.m=load("qorg.qorg.procurement_contracting.evaluation_service","procurement_contracting/evaluation_service.py")

    def criterion(self, **kwargs):
        result=dict(criterion="C",weight=100,maximum_score=10,minimum_passing_score=0,
                    mandatory=0,scoring_method="Individual Average")
        result.update(kwargs)
        return result

    def row(self, **kwargs):
        result=dict(criterion="C",evaluator="e1",score=8,submitted=1)
        result.update(kwargs)
        return result

    def test_missing_score_not_passed_at_zero_threshold(self):
        result=self.m.technical_result([self.criterion()],[],0,final=False)
        self.assertEqual(result[1],"Pending")
        with self.assertRaises(EvaluationError):
            self.m.technical_result([self.criterion()],[],0,final=True)

    def test_score_normalized_against_real_maximum(self):
        self.assertEqual(self.m.technical_result([self.criterion()],[self.row()],70,final=True),
                         (Decimal("80.0000"),"Passed"))

    def test_over_maximum_rejected(self):
        with self.assertRaises(EvaluationError):
            self.m.technical_result([self.criterion()],[self.row(score=11)],70,final=True)

    def test_duplicate_evaluator_rejected(self):
        with self.assertRaises(EvaluationError):
            self.m.technical_result([self.criterion()],[self.row(),self.row()],70,final=True)

    def test_unknown_criterion_rejected(self):
        with self.assertRaises(EvaluationError):
            self.m.technical_result([self.criterion()],[self.row(criterion="X")],0,final=True)

    def test_mandatory_failure_never_overwritten_by_total(self):
        a=self.criterion(scoring_method="Individual Pass Fail",mandatory=1,weight=0)
        b=self.criterion(criterion="B",weight=100)
        result=self.m.technical_result([a,b],[self.row(decision="Fail"),self.row(criterion="B",score=10)],70,final=True)
        self.assertEqual(result,(Decimal("100.0000"),"Failed"))

    def test_minimum_score_applied(self):
        self.assertEqual(self.m.technical_result([self.criterion(minimum_passing_score=9)],[self.row()],70,final=True)[1],"Failed")

    def test_committee_membership_checked(self):
        with self.assertRaises(EvaluationError):
            self.m.technical_result([self.criterion()],[self.row()],70,final=True,members={"different":100})

    def test_weights_from_committee_not_browser(self):
        criteria=[self.criterion(scoring_method="Weighted Member Average")]
        entries=[self.row(score=10,member_weight=100),self.row(evaluator="e2",score=5,member_weight=0)]
        result=self.m.technical_result(criteria,entries,0,final=True,members={"e1":40,"e2":60})
        self.assertEqual(result[0],Decimal("70.0000"))

    def test_unsupported_band_does_not_fake_score(self):
        with self.assertRaises(EvaluationError):
            self.m.technical_result([self.criterion(scoring_method="Measured Value to Score")],[self.row()],0,final=True)

    def test_consensus_missing_rationale_rejected(self):
        with self.assertRaises(EvaluationError):
            self.m.technical_result([self.criterion(scoring_method="Consensus Score")],[self.row()],0,final=True)

    def test_bad_financial_price_rejected(self):
        for row in ({"original_price":0},{"original_price":10,"discounts":11},{"original_price":10,"taxes":-1}):
            with self.assertRaises(EvaluationError):
                self.m.evaluated_price(row)

    def test_nonfinite_and_negative_weights_rejected(self):
        with self.assertRaises(ValueError): decimal("NaN")
        with self.assertRaises(ValueError): require_exact_hundred([-20,120])

    def rank(self, bids, prelim, tech, fin, **override):
        settings=dict(technical_required=True,financial_required=True,technical_weight=70,financial_weight=30,currency="USD")
        settings.update(override)
        return self.m.rank_bids(bids,prelim,tech,fin,**settings)

    def fin(self,price,currency="USD"):
        return dict(original_price=price,currency=currency)

    def tech(self,score=80,result="Passed"):
        return dict(raw_technical_score=score,result=result)

    def test_excluded_cheapest_bid_does_not_set_financial_denominator(self):
        rows,supplier=self.rank([bid("A"),bid("B","S2"),bid("C","S3")],
            {"A":"Responsive","B":"Responsive","C":"Disqualified"},
            {"A":self.tech(),"B":self.tech(result="Failed")},
            {"A":self.fin(100),"B":self.fin(10),"C":self.fin(1)})
        self.assertEqual(supplier,"S1")
        self.assertEqual(rows[0]["financial_score"],Decimal("100.0000"))
        self.assertTrue(all(r["rank"]==0 for r in rows[1:]))

    def test_missing_precheck_rejected(self):
        with self.assertRaises(EvaluationError): self.rank([bid("A")],{},{},{})

    def test_missing_technical_rejected(self):
        with self.assertRaises(EvaluationError): self.rank([bid("A")],{"A":"Responsive"},{},{})

    def test_missing_financial_rejected(self):
        with self.assertRaises(EvaluationError): self.rank([bid("A")],{"A":"Responsive"},{"A":self.tech()},{})

    def test_currency_mismatch_rejected(self):
        with self.assertRaises(EvaluationError):
            self.rank([bid("A")],{"A":"Responsive"},{"A":self.tech()},{"A":self.fin(100,"EUR")})

    def test_all_failed_gives_no_winner(self):
        _,supplier=self.rank([bid("A")],{"A":"Responsive"},{"A":self.tech(result="Failed")},{})
        self.assertIsNone(supplier)

    def test_tie_not_arbitrarily_awarded(self):
        rows,supplier=self.rank([bid("A"),bid("B","S2")],{"A":"Responsive","B":"Responsive"},
                               {"A":self.tech(),"B":self.tech()},{"A":self.fin(100),"B":self.fin(100)})
        self.assertIsNone(supplier)
        self.assertEqual([r["rank"] for r in rows],[1,1])

    def test_financial_only_policy(self):
        rows,supplier=self.rank([bid("A"),bid("B","S2")],{"A":"Responsive","B":"Responsive"},
            {},{"A":self.fin(100),"B":self.fin(200)},technical_required=False,technical_weight=0,financial_weight=100)
        self.assertEqual(supplier,"S1")
        self.assertEqual(rows[1]["financial_score"],Decimal("50.0000"))


    def test_preliminary_only_unique_responsive_supplier(self):
        rows,supplier=self.rank([bid("A"),bid("B","S2")],
            {"A":"Responsive","B":"Non-Responsive"},{},{},
            technical_required=False,financial_required=False,technical_weight=0,financial_weight=0)
        self.assertEqual(supplier,"S1")
        self.assertEqual(rows[0]["recommendation"],"Recommended")
        self.assertEqual(rows[1]["rank"],0)

    def test_preliminary_only_multiple_responsive_suppliers_remain_tied(self):
        rows,supplier=self.rank([bid("A"),bid("B","S2")],
            {"A":"Responsive","B":"Responsive"},{},{},
            technical_required=False,financial_required=False,technical_weight=0,financial_weight=0)
        self.assertIsNone(supplier)
        self.assertEqual([r["rank"] for r in rows],[1,1])
        self.assertTrue(all(r["recommendation"]=="Pending" for r in rows))

    def test_preliminary_only_rejects_fabricated_weights(self):
        with self.assertRaises(EvaluationError):
            self.rank([bid("A")],{"A":"Responsive"},{},{},
                technical_required=False,financial_required=False,technical_weight=0,financial_weight=100)


class RouteTests(Base):
    def setUp(self):
        super().setUp()
        self.m=load("qorg.qorg.procurement_contracting.actions","procurement_contracting/actions.py")
        self.m._submitted_mr=Mock(return_value=Record(name="MR1",custom_procurement_next_action="Create Procurement Process"))
        self.process=Record(name="P1",status="Award Approved",company="C",currency="USD")
        self.f.get_all.side_effect=lambda doctype,**kw:[self.process] if doctype=="Procurement Process" else [Record(name="AW1",awarded_supplier="S1",awarded_amount=100)]
        self.po=Record(supplier="S1",company="C",currency="USD")

    def test_approved_award_allows_native_purchase_order(self):
        self.m.validate_standard_buying_action("MR1","Create Purchase Order",self.po)

    def test_closed_process_allows_awarded_order(self):
        self.process.status="Closed"
        self.m.validate_standard_buying_action("MR1","Create Purchase Order",self.po)

    def test_unapproved_process_blocks_order(self):
        self.process.status="Combined Evaluation Completed"
        with self.assertRaises(Denied):
            self.m.validate_standard_buying_action("MR1","Create Purchase Order",self.po)

    def test_other_supplier_rejected(self):
        self.po.supplier="S2"
        with self.assertRaises(Denied):
            self.m.validate_standard_buying_action("MR1","Create Purchase Order",self.po)

    def test_other_currency_rejected(self):
        self.po.currency="EUR"
        with self.assertRaises(Denied):
            self.m.validate_standard_buying_action("MR1","Create Purchase Order",self.po)

    def test_rfq_bypass_still_blocked(self):
        with self.assertRaises(Denied):
            self.m.validate_standard_buying_action("MR1","Create RFQ")


class StageTests(Base):
    def setUp(self):
        super().setUp()
        self.m=load("qorg.qorg.procurement_contracting.stage_controls","procurement_contracting/stage_controls.py")
        self.doc=Doc(name="P1",status="Combined Evaluation Completed",procurement_method="M")
        self.doc.get_doc_before_save=Mock(return_value=Record(status="Financial Evaluation Approved"))
        self.f.get_doc.return_value=Record()

    def test_cannot_skip_documentary_stages(self):
        self.doc.status="Award Approved"
        with self.assertRaises(Denied): self.m.validate_process_progress(self.doc)

    def test_missing_summary_blocks_transition(self):
        self.f.get_all.return_value=[]
        with self.assertRaises(Denied): self.m.validate_process_progress(self.doc)

    def test_submitted_summary_allows_transition(self):
        self.f.get_all.return_value=[Record(name="SUM")]
        self.m.validate_process_progress(self.doc)

    def test_ambiguous_award_rejected(self):
        self.f.get_all.return_value=[Record(name="A1"),Record(name="A2")]
        with self.assertRaises(Denied): self.m.approved_award("P1")


class PortalTests(Base):
    def setUp(self):
        super().setUp()
        self.u.now_datetime=lambda:datetime(2026,12,26,12)
        self.u.get_datetime=lambda x:x
        module="qorg.qorg.procurement_contracting.settings"
        sys.modules[module]=mod(module,get_setting=lambda *args:1)
        self.m=load("qorg.qorg.procurement_contracting.submission_service","procurement_contracting/submission_service.py")
        self.notice=Record(docstatus=1,published=1,procurement_process="P1",deadline=datetime(2026,12,26,13))
        self.process=Record(status="Published or Invited")
        self.f.get_doc.side_effect=lambda dt,n:self.notice if dt=="Procurement Notice" else self.process

    def test_notice_name_requires_publication(self):
        self.notice.published=0
        with self.assertRaises(Denied): self.m.open_notice("N1")

    def test_notice_must_match_process(self):
        with self.assertRaises(Denied):self.m.open_notice("N1","P2")

    def test_closed_process_rejects_bid(self):
        self.process.status="Submission Closed"
        with self.assertRaises(Denied):self.m.open_notice("N1")

    def test_exact_deadline_closes_submissions(self):
        self.notice.deadline=self.u.now_datetime()
        with self.assertRaises(Denied):self.m.open_notice("N1")

    def test_open_notice_accepted(self):
        self.assertIs(self.m.open_notice("N1","P1"),self.notice)


class ApprovalTests(Base):
    def setUp(self):
        super().setUp()
        name="qorg.qorg.procurement_contracting.material_request"
        sys.modules[name]=mod(name,apply_procurement_policy=Mock(),is_extended_procurement_enabled=lambda doc:True)
        self.m=load("qorg.qorg.finance_period_control.procurement_route","finance_period_control/procurement_route.py")
        self.doc=Doc(doctype="Purchase Order",supplier="S",company="C",currency="USD",project="P",
                     qorg_procurement_method="Direct",qorg_route_reason="test",qorg_route_approval_reference="REF",
                     items=[Record(item_code="I",qty=1,rate=10,amount=10)],
                     qorg_route_approval_status="Approved",qorg_route_approved_by="manager",qorg_route_approved_on="date")
        self.old=Record(self.doc)
        self.doc.get_doc_before_save=Mock(return_value=self.old)

    def test_forged_approval_on_new_document_reset(self):
        self.doc.get_doc_before_save.return_value=None
        self.m._preserve_local_approval(self.doc)
        self.assertEqual(self.doc.qorg_route_approval_status,"Pending")
        self.assertIsNone(self.doc.qorg_route_approved_by)

    def test_reason_change_resets_approval(self):
        self.doc.qorg_route_reason="different"
        self.m._preserve_local_approval(self.doc)
        self.assertEqual(self.doc.qorg_route_approval_status,"Pending")

    def test_unchanged_payload_preserves_server_approval(self):
        self.doc.qorg_route_approved_by="forged"
        self.m._preserve_local_approval(self.doc)
        self.assertEqual(self.doc.qorg_route_approved_by,"manager")


class FileTests(Base):
    def setUp(self):
        super().setUp()
        self.m=load("qorg.qorg.procurement_contracting.private_files","procurement_contracting/private_files.py")
        self.sub=Record(owner="supplier",procurement_process="P1",financial_proposal="/private/files/f.pdf",
                        technical_proposal="/private/files/t.pdf",bid_security=None)
        self.proc=Record(name="P1",status="Opening Completed",two_envelope=1)
        self.f.get_doc.return_value=self.proc
        self.f.get_roles.return_value=["Procurement Manager"]

    def test_financial_file_not_opened_early_by_manager(self):
        self.assertFalse(self.m._can_open(self.sub,self.sub.financial_proposal,"manager"))

    def test_financial_file_open_after_technical_approval(self):
        self.proc.status="Technical Evaluation Approved"
        self.assertTrue(self.m._can_open(self.sub,self.sub.financial_proposal,"manager"))

    def test_supplier_own_file_access_preserved(self):
        self.assertTrue(self.m._can_open(self.sub,self.sub.financial_proposal,"supplier"))

    def test_public_upload_rejected(self):
        doc=Record(doctype="Procurement Submission",name="B",owner="supplier",technical_proposal="/files/t.pdf")
        with self.assertRaises(Denied): self.m.validate_bid_files(doc)


if __name__ == "__main__":
    unittest.main()


class FrameworkOriginTests(Base):
    def setUp(self):
        super().setUp()
        self.engine=load("qorg.qorg.procurement_contracting.contract_engine","procurement_contracting/contract_engine.py")
        self.agreement=Record(procurement_process="P1",company="C",currency="USD",project="PRJ")
        self.process=Record(docstatus=1,status="Closed",company="C",currency="USD",project="PRJ")
        self.f.get_doc.return_value=self.process
        self.f.db.get_value.return_value="C"

    def test_completed_process_permits_matching_agreement(self):
        self.engine.validate_framework_origin(self.agreement)
        self.f.db.get_value.assert_any_call("Procurement Process","P1","name",for_update=True)

    def test_open_draft_and_cancelled_processes_block_agreement(self):
        for status, docstatus in (("Setup Approved",0),("Closed",0),("Closed",2),("Award Approved",1)):
            with self.subTest(status=status,docstatus=docstatus),self.assertRaises(Denied):
                self.process.update(status=status,docstatus=docstatus)
                self.engine.validate_framework_origin(self.agreement)

    def test_framework_scope_must_match_process(self):
        for field,value in (("company","Other"),("currency","EUR"),("project","Other")):
            agreement=Record(self.agreement)
            agreement[field]=value
            with self.subTest(field=field),self.assertRaises(Denied):
                self.engine.validate_framework_origin(agreement)

    def test_project_belongs_to_agreement_company(self):
        self.process.project=None
        self.f.db.get_value.return_value="Other"
        with self.assertRaises(Denied):
            self.engine.validate_framework_origin(self.agreement)
