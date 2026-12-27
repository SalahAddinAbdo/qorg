"""Frappe v16 Dynamic Link contracts and audit evidence preservation."""
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock
from qorg.tests.test_qorg143_security_remediation import Base
from qorg.tests.test_qorg143_remediation import load

ROOT = Path(__file__).resolve().parents[1] / "qorg"

class DynamicLinkSchema(TestCase):
    def test_all_application_doctype_dynamic_links_have_supported_pointer(self):
        for path in ROOT.rglob("doctype/*/*.json"):
            doc = json.loads(path.read_text())
            if doc.get("doctype") != "DocType":
                continue
            fields = {f.get("fieldname"): f for f in doc.get("fields", [])}
            for field in fields.values():
                if field.get("fieldtype") != "Dynamic Link":
                    continue
                with self.subTest(doctype=doc.get("name"), field=field.get("fieldname")):
                    ref = fields.get(field.get("options"), {})
                    self.assertIn(ref.get("fieldtype"), ("Link", "Select"))
                    if ref.get("fieldtype") == "Link":
                        self.assertEqual(ref.get("options"), "DocType")

    def test_evidence_original_reference_remains_stored(self):
        path = ROOT / "doctype/payroll_allocation_result/payroll_allocation_result.json"
        fields = {f["fieldname"]: f for f in json.loads(path.read_text())["fields"]}
        self.assertEqual(fields["evidence_type"]["fieldtype"], "Data")
        self.assertEqual(fields["evidence_reference"]["fieldtype"], "Data")
        self.assertTrue(fields["evidence_reference"]["read_only"])
        self.assertEqual(fields["evidence_payload"]["fieldtype"], "JSON")

class EvidenceLink(Base):
    def setUp(self):
        super().setUp()
        self.origin = load("qorg.qorg.payroll_workforce_allocation.origin", "payroll_workforce_allocation/origin.py")

    def test_actual_single_reference_gets_native_link(self):
        self.f.db.exists = Mock(return_value=True)
        data = {"evidence_type": "Additional Salary", "evidence_reference": "AS-0001"}
        self.assertEqual(self.origin.evidence_document_link(data), {"evidence_document_type":"Additional Salary", "evidence_document":"AS-0001"})
        self.assertEqual(data, {"evidence_type":"Additional Salary","evidence_reference":"AS-0001"})
        self.f.db.exists.assert_called_once_with("Additional Salary","AS-0001")

    def test_composite_or_missing_reference_is_not_a_link(self):
        self.f.db.exists = Mock(return_value=False)
        for data in [
            {"evidence_type":"Combined Evidence","evidence_reference":"Multiple Sources"},
            {"evidence_type":"Timesheet","evidence_reference":"TS-1,TS-2"},
            {"evidence_type":"Timesheet","evidence_reference":"NONEXISTENT"},
        ]:
            self.assertEqual(self.origin.evidence_document_link(data), {})
        self.f.db.exists.assert_called_once_with("Timesheet","NONEXISTENT")
