"""Signature evidence protection, tested against explicit Frappe doubles."""
from unittest.mock import Mock
from qorg.tests.test_qorg143_security_remediation import Base, Denied, Doc
from qorg.tests.test_qorg143_remediation import Record, load

class SignatureIntegrityTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load("qorg.qorg.api.signatures","api/signatures.py")
        self.mapping=Record(signature_role="Employee",mapping_key="employee",employee_signature_field="sig",
            employee_name_field="signer_name",designation_field="designation",signature_date_field="signed_date",
            signature_notes_field="notes",signature_image_field="image",include_signature_notes=1,
            allow_signature_replacement=0,show_signature_date_in_dialog=1)
        self.m._get_mapping=Mock(return_value=(None,self.mapping))
        self.m._get_signature=Mock(return_value=Record(name="SIG-ALICE",full_name="Alice",designation="Manager",signature1="/private/files/example.png"))
        self.f.get_roles.return_value=["Employee"]
        self.doc=Doc(("sig","signer_name","designation","signed_date","notes","image"),doctype="Task",name="T1",
            docstatus=1,sig="SIG-BOB",notes="Original note")
        self.f.db.get_value.return_value="bob"

    def test_other_signer_cannot_change_or_clear_protected_note(self):
        for value in ["Altered",""]:
            with self.assertRaises(Denied):self.m.apply_signature_values(self.doc,"employee",signature_notes=value)
        self.assertEqual(self.doc.notes,"Original note")
        self.assertEqual(self.doc.sig,"SIG-BOB")

    def test_absent_note_retained_without_changing_signature(self):
        result=self.m.apply_signature_values(self.doc,"employee")
        self.assertFalse(result["changed"]);self.assertEqual(self.doc.notes,"Original note")

    def test_original_signer_can_update_note_with_no_signature_replacement(self):
        self.f.db.get_value.return_value="alice"
        result=self.m.apply_signature_values(self.doc,"employee",signature_notes="Updated note")
        self.assertTrue(result["changed"]);self.assertEqual(self.doc.sig,"SIG-BOB")

    def test_explicit_replacement_keeps_original_configuration_behavior(self):
        self.mapping["allow_signature_replacement"]=1
        result=self.m.apply_signature_values(self.doc,"employee",signature_notes="New note")
        self.assertTrue(result["changed"]);self.assertEqual(self.doc.sig,"SIG-ALICE")

    def test_cancelled_document_is_not_signable(self):
        self.doc.docstatus=2
        with self.assertRaises(Denied):self.m.apply_signature_values(self.doc,"employee")
        self.m._get_signature.assert_not_called()

    def test_duplicate_field_mapping_rejected(self):
        self.mapping["designation_field"]="signer_name"
        with self.assertRaises(Denied):self.m._mapping_fields(self.mapping)

    def test_dialog_note_edit_is_protected(self):
        self.f.get_doc.return_value=self.doc
        response=self.m.get_signature_dialog_context("Task","T1","employee")
        self.assertTrue(response["signature_notes_read_only"])
        self.assertFalse(response["show_signature_date_in_dialog"])
        self.assertEqual(response["signature_notes"],"Original note")
        self.f.get_roles.return_value=[]
        with self.assertRaises(Denied):self.m.get_signature_dialog_context("Task","T1","employee")

    def test_cancelled_document_does_not_open_signature_context(self):
        self.doc.docstatus=2
        self.f.get_doc.return_value=self.doc
        with self.assertRaises(Denied):
            self.m.get_signature_dialog_context("Task","T1","employee")
        self.m._get_mapping.assert_not_called()

    def test_disabled_historical_default_does_not_conflict_with_active_default(self):
        import sys
        from unittest.mock import patch
        from qorg.tests.test_qorg143_security_remediation import mod
        with patch.dict(sys.modules, {"frappe.model.document": mod("document", Document=object)}):
            m = load("qorg.qorg.doctype.employee_signature.employee_signature",
                     "doctype/employee_signature/employee_signature.py")
        doc = m.EmployeeSignature()
        doc.is_employee="No"; doc.full_name="Alice"; doc.user_id="alice"
        doc.doctype="Employee Signature"; doc.name="OLD"; doc.is_default=1; doc.disabled=1
        m.EmployeeSignature.validate(doc)
        self.f.db.exists.assert_called_once_with("User","alice")
        doc.disabled=0
        with self.assertRaises(Denied):
            m.EmployeeSignature.validate(doc)
