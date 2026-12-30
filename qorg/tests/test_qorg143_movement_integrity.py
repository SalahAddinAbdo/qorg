"""No-site regression checks for schema order and HR movement integration."""
import ast
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock

from qorg.tests.test_qorg143_remediation import load
from qorg.tests.test_qorg143_security_remediation import Base, Denied, Doc

ROOT = Path(__file__).resolve().parents[1]
LIFE = "qorg.qorg.employee_lifecycle"
MOVEMENT = ROOT / "qorg/employee_lifecycle/movement_provisioning.py"


class DynamicLinkDefinitionTests(TestCase):
    def test_custom_field_definitions_create_pointer_before_dynamic_link(self):
        """Frappe validates each new Custom Field, not only the final schema."""
        issues = []

        def check(path, fields, native=False):
            if not isinstance(fields, list):
                return
            fields = [f for f in fields if isinstance(f, dict)
                      and "fieldname" in f and "fieldtype" in f]
            index = {f["fieldname"]: (i, f) for i, f in enumerate(fields)}
            for i, field in enumerate(fields):
                if field["fieldtype"] != "Dynamic Link":
                    continue
                pointer = index.get(field.get("options"))
                # External standard pointers cannot be assessed from
                # literal custom-field definitions in isolation.
                if pointer is None:
                    if native:
                        issues.append((str(path), field["fieldname"], "missing pointer"))
                    continue
                j, definition = pointer
                if not (definition["fieldtype"] == "Select"
                        or (definition["fieldtype"] == "Link" and definition.get("options") == "DocType")):
                    issues.append((str(path), field["fieldname"], "invalid pointer"))
                elif not native and j >= i:
                    issues.append((str(path), field["fieldname"], "pointer must be created first"))

        for path in ROOT.rglob("*.json"):
            if "tests" in path.parts:
                continue
            obj = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(obj, dict) and obj.get("doctype") == "DocType":
                check(path, obj.get("fields"), native=True)
            elif isinstance(obj, dict):
                for value in obj.values():
                    check(path, value)
            elif isinstance(obj, list):
                check(path, obj)
        for path in ROOT.rglob("*.py"):
            if "tests" in path.parts or "report" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.List):
                    continue
                try:
                    value = ast.literal_eval(node)
                except (ValueError, TypeError, SyntaxError):
                    continue
                check(path, value)
        self.assertEqual(issues, [])

    def test_movement_display_order_and_dependency_chain(self):
        definitions = next(ast.literal_eval(node.value)
                           for node in ast.parse(MOVEMENT.read_text()).body
                           if isinstance(node, ast.Assign)
                           and any(isinstance(t, ast.Name) and t.id == "COMMON" for t in node.targets))
        by_name = {f["fieldname"]: f for f in definitions}
        self.assertEqual(by_name["qorg_approved_reference_doctype"]["insert_after"], "qorg_movement_reason")
        self.assertEqual(by_name["qorg_approved_reference"]["options"], "qorg_approved_reference_doctype")
        self.assertEqual(by_name["qorg_approved_reference"]["insert_after"], "qorg_approved_reference_doctype")
        self.assertEqual(by_name["qorg_movement_column"]["insert_after"], "qorg_approved_reference")


class MovementIntegrityTests(Base):
    def setUp(self):
        super().setUp()
        self.m = load(LIFE + ".movements", "employee_lifecycle/movements.py")
        self.fields = ("qorg_payroll_impact", "qorg_salary_structure_assignment",
                       "qorg_funding_impact", "qorg_workforce_funding_plan",
                       "qorg_contract_impact", "qorg_contract_amendment")
        self.doc = Doc(self.fields, employee="EMP-1")
        self.doc.meta.get_label = lambda field: field

    def test_native_property_uses_fieldname_not_label_and_ignores_header_context(self):
        doc=Doc(("promotion_details","company","department"), doctype="Employee Promotion",
                company="C", department="Current", promotion_details=[
                    Doc(property="Designation", fieldname="designation", current="Old",new="New")])
        self.assertEqual(self.m._changed_properties(doc),{"designation":"New"})
        doc.promotion_details=[]
        doc.revised_ctc=120
        doc.current_ctc=100
        self.assertEqual(self.m._changed_properties(doc),{"ctc":120})

    def test_native_transfer_company_requires_actual_new_company(self):
        doc=Doc(("transfer_details","company","department"),doctype="Employee Transfer",
                company="A",department="Current",new_company="B",transfer_details=[
                    Doc(property="Department",fieldname="department",current="Current",new="New")])
        self.assertEqual(self.m._changed_properties(doc),{"department":"New","company":"B"})

    def test_service_assignment_after_relieving_date_blocked(self):
        self.f.get_doc.return_value=Doc(date_of_joining="2026-01-01",relieving_date="2026-06-30")
        with self.assertRaisesRegex(Denied, "Relieving Date"):
            self.m._validate_service_period("EMP-1","2026-07-01","Salary Structure Assignment")

    def test_required_active_impact_cannot_be_missing(self):
        self.doc.qorg_payroll_impact = 1
        with self.assertRaisesRegex(Denied, "required"):
            self.m._validate_impact_links(self.doc)

    def test_valid_salary_and_funding_drafts_remain_supported(self):
        self.doc.qorg_payroll_impact = self.doc.qorg_funding_impact = 1
        self.doc.qorg_salary_structure_assignment = "SAL-1"
        self.doc.qorg_workforce_funding_plan = "PLAN-1"
        self.f.get_doc.return_value = Doc(employee="EMP-1", docstatus=0)
        self.m._validate_impact_links(self.doc)
        self.assertEqual(self.f.get_doc.call_count, 2)

    def test_other_employee_salary_or_funding_is_rejected(self):
        for link in ("qorg_salary_structure_assignment", "qorg_workforce_funding_plan"):
            with self.subTest(link=link):
                self.doc[link] = "OTHER"
                self.f.get_doc.return_value = Doc(employee="EMP-2", docstatus=1)
                with self.assertRaisesRegex(Denied, "same Employee"):
                    self.m._validate_impact_links(self.doc)
                self.doc[link] = None

    def test_cancelled_link_is_rejected(self):
        self.doc.qorg_salary_structure_assignment = "SAL"
        self.f.get_doc.return_value = Doc(employee="EMP-1", docstatus=2)
        with self.assertRaisesRegex(Denied, "cancelled"):
            self.m._validate_impact_links(self.doc)

    def test_contract_amendment_uses_employee_on_parent_contract(self):
        self.doc.qorg_contract_amendment = "AMEND"
        amendment = Doc(contract="CONTRACT", docstatus=0)
        contract = Doc(qorg_employee="EMP-2", docstatus=1)
        self.f.get_doc.side_effect = lambda dt, name: amendment if dt == "Contract Amendment" else contract
        with self.assertRaisesRegex(Denied, "same Employee"):
            self.m._validate_impact_links(self.doc)
        contract.qorg_employee = "EMP-1"
        self.m._validate_impact_links(self.doc)
        contract.docstatus = 2
        with self.assertRaisesRegex(Denied, "cancelled"):
            self.m._validate_impact_links(self.doc)

    def test_native_employee_party_supported_and_conflicting_party_rejected(self):
        self.doc.qorg_contract_amendment = "AMEND"
        amendment = Doc(contract="CONTRACT", docstatus=0)
        contract = Doc(party_type="Employee", party_name="EMP-1", docstatus=0)
        self.f.get_doc.side_effect = lambda dt, name: amendment if dt == "Contract Amendment" else contract
        self.m._validate_impact_links(self.doc)
        contract.qorg_employee = "EMP-2"
        with self.assertRaisesRegex(Denied, "inconsistent"):
            self.m._validate_impact_links(self.doc)

    def test_timeline_respects_doctype_and_record_permissions(self):
        self.f.get_meta.return_value = Doc(("employee", "qorg_employee")).meta
        employee = Doc(name="EMP-1")
        visible = Doc(("promotion_date",), name="P1", promotion_date="2026-01-01", docstatus=1)
        hidden = Doc(("promotion_date",), name="P2", promotion_date="2026-04-01", docstatus=1)
        visible.has_permission = Mock(return_value=True)
        hidden.has_permission = Mock(return_value=False)
        self.f.has_permission = Mock(side_effect=lambda dt, kind: dt == "Employee Promotion")
        self.f.get_list = Mock(return_value=["P1", "P2"])
        self.f.get_doc.side_effect = lambda dt, name: {"EMP-1": employee, "P1": visible, "P2": hidden}[name]
        rows = self.m.employee_movement_timeline("EMP-1")
        self.assertEqual([r["name"] for r in rows], ["P1"])
        employee.check_permission.assert_called_once_with("read")
        self.f.get_list.assert_called_once_with("Employee Promotion",
            filters={"employee": "EMP-1", "docstatus": ["<", 2]}, pluck="name", limit_page_length=0)
        self.f.get_all.assert_not_called()

    def test_timeline_does_not_disclose_amendments_of_unreadable_contract(self):
        self.f.get_meta.return_value = Doc(("employee", "qorg_employee")).meta
        employee = Doc(name="EMP-1")
        contract = Doc(name="C1")
        contract.has_permission = Mock(return_value=False)
        self.f.has_permission = Mock(side_effect=lambda dt, kind: dt in ("Contract", "Contract Amendment"))
        self.f.get_list = Mock(return_value=["C1"])
        self.f.get_doc.side_effect = lambda dt, name: employee if dt == "Employee" else contract
        self.assertEqual(self.m.employee_movement_timeline("EMP-1"), [])
        self.f.get_list.assert_called_once_with("Contract",
            filters={"qorg_employee": "EMP-1", "docstatus": ["<", 2]}, pluck="name", limit_page_length=0)
