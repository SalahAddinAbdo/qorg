"""Review sources must never be inferred from general read access."""
from unittest.mock import Mock, patch
from qorg.tests.test_qorg143_security_remediation import Base, Doc, mod
from qorg.tests.test_qorg143_remediation import load


class ReviewQueueTests(Base):
    def setUp(self):
        super().setUp()
        self.review = load("qorg.qorg.experience.review_queue", "experience/review_queue.py")
        self.f.get_meta.return_value = Doc(istable=False, issingle=False)
        self.f.get_doc.return_value = Doc(docstatus=0, modified_by="other", modified="2026-01-01")
        self.f.db.exists.return_value = True

    def test_not_acted_shared_record_is_review_not_approval(self):
        self.review._share_events = Mock(return_value={("Task","T1"):"2026-01-02", ("Task","T2"):"2026-01-02"})
        self.f.has_permission.side_effect = lambda dt, ptype, doc: doc == "T1"
        self.review.has_responded = Mock(return_value=False)
        rows = self.review.review_items({"user":"alice","scope":"personal","complete":True}, "share")
        self.assertEqual([row["route"] for row in rows], [["Form","Task","T1"]])
        self.assertEqual(rows[0]["action_kind"],"review")
        self.assertFalse(rows[0]["assignment_known"])

    def test_read_only_history_does_not_count_as_response(self):
        self.f.db.exists.side_effect = lambda dt, spec: dt == "DocType"
        doc = Doc(modified_by="other",modified="2026-01-03")
        self.assertFalse(self.review.has_responded("Task","T1",doc,"alice","2026-01-02"))
        self.assertTrue(self.review.has_responded("Task","T1",Doc(modified_by="alice",modified="2026-01-03"),"alice","2026-01-02"))
        self.f.db.exists.side_effect = lambda dt, spec: dt in ("DocType","Comment")
        self.assertTrue(self.review.has_responded("Task","T1",doc,"alice","2026-01-02"))

    def test_cancelled_and_responded_mentions_are_excluded(self):
        self.review._mention_events = Mock(return_value={("Task","T1"):"2026-01-02",("Task","T2"):"2026-01-02",("Task","T3"):"2026-01-02"})
        self.f.get_doc.side_effect = lambda dt,n: Doc(docstatus=2 if n=="T1" else 1)
        self.review.has_responded = Mock(side_effect=lambda dt,n,*args:n=="T2")
        rows = self.review.review_items({"user":"alice","complete":True}, "mention")
        self.assertEqual([row["key"] for row in rows],["Task:T3"])
        self.assertEqual(self.review.review_items({"user":"other","complete":True}, "mention"),[])
        self.assertEqual(self.review.review_items({"user":"alice","scope":"management","complete":True}, "mention"),[])

    def test_named_shares_not_everyone_and_assignment_created_share_excluded(self):
        self.review._rows=Mock(return_value=[Doc(share_doctype="Task",share_name="T1",creation="2026-01-01"),Doc(share_doctype="Task",share_name="T2",creation="2026-01-01")])
        self.f.db.exists.side_effect = lambda dt,spec: dt=="DocType" or (dt=="ToDo" and spec["reference_name"]=="T2")
        self.assertEqual(self.review._share_events("alice"),{("Task","T1"):"2026-01-01"})
        filters=self.review._rows.call_args.args[1]
        self.assertEqual(filters["user"],"alice")
        self.assertEqual(filters["everyone"],0)

    def test_company_scope_does_not_broaden_results(self):
        self.review._share_events=Mock(return_value={("Task","T1"):"2026-01-01",("Task","T2"):"2026-01-01"})
        self.review.has_responded=Mock(return_value=False)
        with patch.dict("sys.modules", {"qorg.qorg.experience.context":mod("context",document_company_keys=lambda *a,**k:{("Task","T2")})}):
            rows=self.review.review_items({"user":"alice","company":"Example","complete":True},"share")
        self.assertEqual([r["key"] for r in rows],["Task:T2"])

    def test_managed_supervisor_share_requires_explicit_review_notification(self):
        self.review._rows = Mock(return_value=[
            Doc(name="S1", share_doctype="Task", share_name="T1", creation="2026-01-01"),
            Doc(name="S2", share_doctype="Task", share_name="T2", creation="2026-01-01"),
            Doc(name="S3", share_doctype="Task", share_name="T3", creation="2026-01-01")])
        self.f.db.exists.side_effect = lambda dt, spec: (dt == "DocType"
            or (dt == "Managed Task Share" and spec["docshare"] in ("S1", "S2"))
            or (dt == "Notification Log" and spec["document_name"] == "T2"))
        self.assertEqual(self.review._share_events("alice"),
            {("Task", "T2"): "2026-01-01", ("Task", "T3"): "2026-01-01"})

    def test_widget_schema_accepts_every_registered_work_provider(self):
        import json
        from pathlib import Path
        schema = json.loads((Path(__file__).resolve().parents[1] / "qorg" /
            "doctype/widget_definition/widget_definition.json").read_text())
        choices = next(f["options"].splitlines() for f in schema["fields"]
                       if f["fieldname"] == "work_provider_key")
        catalog = load("qorg.qorg.experience.widget_catalog", "experience/widget_catalog.py")
        self.assertTrue({record["work_provider_key"] for record in catalog.work_provider_records()}.issubset(choices))

    def test_widget_audit_reports_incompatible_page_binding(self):
        audit = load("qorg.qorg.experience.widget_audit", "experience/widget_audit.py")
        self.assertEqual(audit.binding_issues("my-work-center", {"executive", "work_content"}),
                         ["Binding outside declared surfaces: executive"])
        self.assertEqual(audit.binding_issues("my-work-center, executive-brief", {"executive", "my_work"}), [])
