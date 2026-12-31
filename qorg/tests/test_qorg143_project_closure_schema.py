"""Isolated tests for Project Closure form and readiness schema alignment."""
import ast
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

class ChildRow(dict):
    def set(self, field, value):
        self[field] = value


ROOT = Path(__file__).resolve().parents[1] / "qorg/doctype"


class TestProjectClosureSchema(unittest.TestCase):
    def setUp(self):
        path = ROOT / "project_closure/project_closure.py"
        tree = ast.parse(path.read_text())
        node = next(n for n in tree.body if isinstance(n, ast.ClassDef))
        self.unique = Mock()
        self.settings = SimpleNamespace(require_final_technical_report=False,
                                        require_final_financial_report=False,
                                        require_archive_reference=False)
        ns = {"Document": object, "validate_dates": Mock(), "validate_team_employee": Mock(),
              "unique_child_rows": self.unique, "average_ratings": Mock(),
              "assess_closure": Mock(return_value={"ready": True}),
              "get_project_cycle_settings": lambda: self.settings}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), ns)
        self.cls = ns["ProjectClosure"]

    def document(self, status):
        doc = self.cls()
        doc.name = "PCL-2026-00001"
        doc.closure_code = None
        doc.project = "PROJECT-UAT"
        doc.planned_closure_date = doc.actual_closure_date = None
        doc.closure_coordinator = "EMP-UAT"
        doc.get = lambda field: {"checklist_items": [ChildRow(status=status)], "outstanding_actions": []}.get(field)
        return doc

    def test_generated_code_is_not_required_before_insert(self):
        meta = json.loads((ROOT / "project_closure/project_closure.json").read_text())
        field = next(f for f in meta["fields"] if f["fieldname"] == "closure_code")
        self.assertEqual(field["reqd"], 0)
        self.assertEqual(field["read_only"], 1)
        self.assertEqual(field["no_copy"], 1)
        doc = self.document("Complete")
        doc.validate()
        self.assertEqual(doc.closure_code, doc.name)

    def test_existing_code_is_preserved(self):
        doc = self.document("Complete")
        doc.closure_code = "HISTORICAL"
        doc.validate()
        self.assertEqual(doc.closure_code, "HISTORICAL")

    def test_resolved_statuses_can_pass_readiness(self):
        for status in ("Complete", "Complete with Exception", "Not Applicable"):
            with self.subTest(status=status):
                doc = self.document(status)
                doc._readiness()
                self.assertEqual(doc.overall_closure_status, "Ready for Closure")

    def test_pending_or_unknown_status_blocks_readiness(self):
        for status in ("Pending", None, "Unexpected"):
            with self.subTest(status=status):
                doc = self.document(status)
                doc._readiness()
                self.assertEqual(doc.overall_closure_status, "Not Ready")

    def test_duplicates_use_current_schema(self):
        doc = self.document("Complete")
        doc.validate()
        self.assertEqual(self.unique.call_args_list[0].args[2], ("closure_domain", "item_code"))
        self.assertEqual(self.unique.call_args_list[1].args[2], ("action_title", "responsible_employee", "due_date"))

    def test_checklist_codes_generated_and_existing_codes_preserved(self):
        doc = self.document("Complete")
        rows = [ChildRow(status="Complete", item_code="CL-001"),
                ChildRow(status="Pending"), ChildRow(status="Complete", item_code="LEGACY"),
                ChildRow(status="Complete")]
        doc.get = lambda field: rows if field == "checklist_items" else []
        doc._assign_checklist_codes()
        self.assertEqual([r["item_code"] for r in rows], ["CL-001", "CL-002", "LEGACY", "CL-003"])
        rows.reverse()
        doc._assign_checklist_codes()
        self.assertEqual([r["item_code"] for r in rows], ["CL-003", "LEGACY", "CL-002", "CL-001"])

    def test_checklist_code_is_derived_not_user_required(self):
        meta = json.loads((ROOT / "closure_checklist_item/closure_checklist_item.json").read_text())
        field = next(f for f in meta["fields"] if f["fieldname"] == "item_code")
        self.assertEqual((field["reqd"], field["read_only"], field["no_copy"]), (0, 1, 1))
        self.assertEqual(next(f for f in meta["fields"] if f["fieldname"] == "requirement")["reqd"], 1)

    def test_unfinished_action_blocks_readiness(self):
        doc = self.document("Complete")
        doc.get = lambda field: {"checklist_items": [ChildRow(status="Complete")],
                                 "outstanding_actions": [{"status": "Open"}]}.get(field)
        doc._readiness()
        self.assertEqual(doc.overall_closure_status, "Not Ready")


if __name__ == "__main__":
    unittest.main()
