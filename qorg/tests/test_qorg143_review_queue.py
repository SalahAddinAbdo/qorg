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
        self.review._rows=Mock(return_value=[Doc(share_doctype="Task",share_name="T1",write=1,creation="2026-01-01"),Doc(share_doctype="Task",share_name="T2",write=1,creation="2026-01-01")])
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
            Doc(name="S1", share_doctype="Task", share_name="T1", write=1, creation="2026-01-01"),
            Doc(name="S2", share_doctype="Task", share_name="T2", write=1, creation="2026-01-01"),
            Doc(name="S3", share_doctype="Task", share_name="T3", write=1, creation="2026-01-01")])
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

    def test_read_only_task_is_not_review_work_even_when_shared(self):
        self.review._rows = Mock(return_value=[
            Doc(name="S1", share_doctype="Task", share_name="T1", write=0, creation="2026-01-01"),
            Doc(name="S2", share_doctype="Task", share_name="T2", write=1, creation="2026-01-01"),
            Doc(name="S3", share_doctype="Purchase Invoice", share_name="P1", write=0, creation="2026-01-01")])
        self.f.db.exists.side_effect = lambda dt, spec: dt == "DocType" or dt == "Notification Log"
        self.assertEqual(self.review._share_events("alice"),
                         {("Task", "T2"): "2026-01-01", ("Purchase Invoice", "P1"): "2026-01-01"})

    def test_section_preview_matches_full_counts_and_configured_placement(self):
        import ast
        from pathlib import Path
        path = Path(__file__).resolve().parents[1] / "qorg/experience/my_work.py"
        tree = ast.parse(path.read_text())
        nodes = [n for n in tree.body if (isinstance(n, ast.FunctionDef)
                 and n.name in ("work_section", "section_views"))
                 or (isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                     and n.targets[0].id == "SECTION_KEYS")]
        ns = {}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), ns)
        rows = [{"key": str(i), "provider": "todo", "severity": "overdue"} for i in range(60)]
        rows += [{"key":"M", "provider":"shared_review", "severity":"info"},
                 {"key":"R", "provider":"mentioned_review", "severity":"info"},
                 {"key":"D", "provider":"workflow", "severity":"pending"}]
        counts, previews = ns["section_views"](rows, {"todo":"My Responsibilities",
            "shared_review":"More Work Categories", "mentioned_review":"Review Requests",
            "workflow":"Needs Attention"}, {"todo":3})
        self.assertEqual(counts["all"], {"responsibility":60,"attention":1,"more":1,"review":1})
        self.assertEqual(counts["overdue"]["responsibility"],60)
        self.assertEqual(len(previews["all"]["responsibility"]),3)
        self.assertEqual(previews["all"]["attention"][0]["key"],"D")
        self.assertEqual(previews["all"]["more"][0]["key"],"M")
        self.assertEqual(previews["all"]["review"][0]["key"],"R")
        self.assertEqual(sum(counts["all"].values()),len(rows))

    def test_saved_section_order_uses_supported_unique_rows_only(self):
        import ast
        from pathlib import Path
        path = Path(__file__).resolve().parents[1] / "qorg/experience/page_presentation.py"
        tree = ast.parse(path.read_text())
        nodes = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name == "configured_sections")
                 or (isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "SECTIONS")]
        ns = {}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), ns)
        doc = {"my_work_page_sections":[{"section_key":"Responsibilities","enabled":1,"sequence":30},
                    {"section_key":"Review Requests","enabled":0,"sequence":10},
                    {"section_key":"Review Requests","enabled":1,"sequence":20},
                    {"section_key":"Workload","enabled":1,"sequence":5}]}
        self.assertEqual([(r["key"],r["enabled"]) for r in ns["configured_sections"](doc,"my_work")],
                         [("Review Requests",False),("Responsibilities",True)])

    def test_operational_assets_are_content_versioned_in_desk(self):
        import hashlib
        import runpy
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        hooks = runpy.run_path(str(root / "hooks.py"))
        for hook, relative in (("app_include_js", "js/experience_page_components.js"),
                               ("app_include_css", "css/experience_shared_pages.css")):
            digest = hashlib.sha256((root / "public" / relative).read_bytes()).hexdigest()[:12]
            base = "/assets/qorg/" + relative
            self.assertIn(base + "?v=" + digest, hooks[hook])
            self.assertNotIn(base, hooks[hook])

    def test_purchase_policy_fields_balanced_when_empty_and_when_populated(self):
        import ast
        from pathlib import Path
        path = Path(__file__).resolve().parents[1] / "qorg/layout_closure/material_request_layout.py"
        tree = ast.parse(path.read_text())
        node = next(n for n in tree.body if isinstance(n, ast.Assign)
                    and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "PROCUREMENT_FIELDS")
        fields = ast.literal_eval(node.value)
        split = fields.index("qorg_procurement_policy_column_2")
        stop = fields.index("route_planning_section")
        left, right = fields[1:split], fields[split+1:stop]
        self.assertEqual((len(left), len(right)), (4,5))
        always_visible = {"custom_procurement_type","custom_procurement_risk_level",
                          "custom_estimated_procurement_value","custom_minimum_quotations",
                          "custom_requires_procurement_process"}
        self.assertEqual((len(set(left)&always_visible), len(set(right)&always_visible)), (2,3))
