"""Regression checks for derived, read-only project form fields."""
import ast
import json
import datetime
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "qorg/doctype"


def metadata(doctype, field):
    doc = json.loads((ROOT / doctype / (doctype + ".json")).read_text())
    return next(f for f in doc["fields"] if f["fieldname"] == field)


class TestProjectDerivedFields(unittest.TestCase):
    def test_progress_period_label_is_server_generated_not_required_on_desk(self):
        field = metadata("project_progress_update", "reporting_period_label")
        self.assertEqual((field["reqd"], field["read_only"], field["no_copy"]), (0, 1, 1))
        self.assertEqual(metadata("project_progress_update", "period_start_date")["reqd"], 1)
        self.assertEqual(metadata("project_progress_update", "period_end_date")["reqd"], 1)

    def test_progress_period_label_uses_dates_or_explicit_custom_title(self):
        path = ROOT / "project_progress_update/project_progress_update.py"
        tree = ast.parse(path.read_text())
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef))
        ns = {"Document": object, "getdate": datetime.date.fromisoformat}
        exec(compile(ast.Module(body=[cls], type_ignores=[]), str(path), "exec"), ns)
        doc = ns["ProjectProgressUpdate"]()
        doc.period_start_date, doc.period_end_date = "2026-12-01", "2026-12-31"
        doc.custom_period_title = ""
        self.assertEqual(doc._period_label(), "2026-12-01 – 2026-12-31")
        doc.custom_period_title = "  December final report  "
        self.assertEqual(doc._period_label(), "December final report")

    def test_indicator_sector_is_server_derived_and_result_remains_mandatory(self):
        field = metadata("project_indicator", "sector")
        self.assertEqual((field["reqd"], field["read_only"]), (0, 1))
        self.assertEqual(metadata("project_indicator", "project_result")["reqd"], 1)
        source = (ROOT / "project_indicator/project_indicator.py").read_text()
        self.assertIn("if not result.sector: frappe.throw", source)
        self.assertIn("self.sector=result.sector", source)


if __name__ == "__main__":
    unittest.main()
