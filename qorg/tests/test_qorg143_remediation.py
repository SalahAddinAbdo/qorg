"""Regression tests for qorg-main143 remediation batch 1.

These tests run without Bench using explicit fake Frappe interfaces. They
exercise the real resolver and graph-builder Python; they are not site tests.
Run from the repository root:
    python -m unittest qorg.tests.test_qorg143_remediation -v
"""
import ast
import importlib.util
import json
import runpy
import sys
import unittest
from datetime import date
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "qorg"
FOUNDATION = "qorg.qorg.enterprise_foundation"
CYCLES = "qorg.qorg.document_cycles"
EXPERIENCE = "qorg.qorg.experience"


def load(name, relative_path):
    """Load fresh source inside a patch.dict(sys.modules) context."""
    spec = importlib.util.spec_from_file_location(name, APP / relative_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class Record(dict):
    __getattr__ = dict.get


def cint(value):
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return 0


def fake_frappe():
    frappe = ModuleType("frappe")
    utils = ModuleType("frappe.utils")
    utils.cint = cint
    utils.flt = lambda value: float(value or 0)
    utils.getdate = lambda value: value if isinstance(value, date) else date.fromisoformat(value)
    utils.nowdate = lambda: "2026-06-15"
    utils.today = utils.nowdate
    frappe.utils = utils
    frappe.parse_json = json.loads
    frappe.db = Mock()
    frappe.get_cached_doc = Mock()
    frappe.has_permission = Mock(return_value=True)
    return frappe, utils


class HookTests(unittest.TestCase):
    def test_final_wildcard_contains_journey_and_all_guards(self):
        events = runpy.run_path(str(ROOT / "hooks.py"))["doc_events"]["*"]
        self.assertEqual(events["on_update"], "qorg.qorg.experience.journey_events.enqueue_refresh")
        for event in ("before_insert", "before_save", "before_submit", "before_cancel",
                      "before_update_after_submit", "on_trash"):
            self.assertIn("qorg.qorg.enterprise_foundation.policy_enforcement.enforce_model_policy", [events[event]] if isinstance(events[event], str) else events[event])
        self.assertEqual(events["validate"], "qorg.qorg.workflow.permissions.validate_responsible_user")

    def test_doc_events_dict_has_no_duplicate_literal_keys(self):
        tree = ast.parse((ROOT / "hooks.py").read_text())
        declaration = next(
            n.value for n in tree.body if isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "doc_events" for t in n.targets)
            and isinstance(n.value, ast.Dict)
        )
        keys = [k.value for k in declaration.keys if isinstance(k, ast.Constant)]
        self.assertEqual(len(keys), len(set(keys)))

    def test_supported_root_enqueues_once_after_commit(self):
        frappe, utils = fake_frappe()
        frappe.enqueue = Mock()
        with patch.dict(sys.modules, {"frappe": frappe, "frappe.utils": utils}):
            module = load(EXPERIENCE + ".journey_events", "experience/journey_events.py")
            module._supported_doctypes = lambda: {"Project"}
            doc = SimpleNamespace(doctype="Project", name="P-1", is_new=lambda: False)
            module.enqueue_refresh(doc)
            self.assertEqual(frappe.enqueue.call_count, 1)
            kwargs = frappe.enqueue.call_args.kwargs
            self.assertTrue(kwargs["enqueue_after_commit"])
            self.assertTrue(kwargs["deduplicate"])
            self.assertEqual(kwargs["job_id"], "qorg-journey-Project-P-1")
            module.enqueue_refresh(SimpleNamespace(doctype="Unrelated", name="1"))
            module.enqueue_refresh(SimpleNamespace(doctype="Project", name="2", is_new=lambda: True))
            self.assertEqual(frappe.enqueue.call_count, 1)


class FeatureTests(unittest.TestCase):
    def setUp(self):
        self.frappe, utils = fake_frappe()
        self.context = patch.dict(sys.modules, {"frappe": self.frappe, "frappe.utils": utils})
        self.context.start()
        self.addCleanup(self.context.stop)
        self.effective = load(FOUNDATION + ".effective_settings", "enterprise_foundation/effective_settings.py")
        self.gates = load(FOUNDATION + ".feature_gates", "enterprise_foundation/feature_gates.py")
        self.features = load(FOUNDATION + ".features", "enterprise_foundation/features.py")
        self.site = []
        self.company = None
        self.globals = Record(qorg_enable_extended_procurement=1)
        self.frappe.db.exists.side_effect = lambda dt, name: name in (
            "Company Feature Settings", "Feature Control Center", "Buying Settings", "Employee", "Project"
        )
        self.frappe.db.get_value.side_effect = self.get_value
        self.frappe.get_cached_doc.side_effect = self.get_cached_doc

    def get_value(self, doctype, filters, field):
        if doctype == "Company Feature Settings":
            if not self.company:
                return None
            if isinstance(filters, str):
                return self.company.get(field) if filters == "CFS-A" else None
            if filters.get("company") != "A":
                return None
            if "enabled" in filters and filters["enabled"] != self.company.enabled:
                return None
            return "CFS-A" if field == "name" else self.company.get(field)
        if doctype in ("Employee", "Project") and field == "company":
            return "A"
        return None

    def get_cached_doc(self, doctype, name=None):
        if doctype == "Company Feature Settings":
            return self.company
        if doctype == "Feature Control Center":
            return Record(site_features=self.site)
        if doctype == "Buying Settings":
            return self.globals
        raise AssertionError(doctype)

    def set_company(self, *, enabled=1, mode="Extensions", rows=(), **fields):
        self.company = Record(enabled=enabled, operating_mode=mode, features=list(rows), **fields)
        self.company.meta = SimpleNamespace(has_field=lambda field: field in self.company)
        return self.company

    @staticmethod
    def row(key, state="Enabled", mode="Inherit", start=None, end=None):
        return Record(feature_key=key, feature_state=state, operating_mode=mode,
                      effective_from=start, effective_to=end, configuration=None)

    def test_disabled_company_record_does_not_activate_child_gate(self):
        self.set_company(enabled=0, enable_asset_custody_controls=1)
        self.assertFalse(self.gates.company_gate_enabled("A", "enable_asset_custody_controls"))
        self.frappe.db.get_value.assert_called_with(
            "Company Feature Settings", {"company": "A", "enabled": 1}, "name"
        )

    def test_check_and_select_values_are_canonical(self):
        for value, expected in [(1, True), ("1", True), (0, False), ("0", False),
                                ("Enabled", True), ("Disabled", False), ("Use Global", False)]:
            with self.subTest(value=value):
                self.set_company(enable_asset_custody_controls=value)
                self.assertEqual(self.gates.company_gate_enabled("A", "enable_asset_custody_controls"), expected)

    def test_missing_settings_and_field_keep_default(self):
        self.assertFalse(self.gates.company_gate_enabled("B", "missing"))
        self.assertTrue(self.gates.company_gate_enabled("B", "missing", default=True))
        self.set_company()
        self.assertFalse(self.gates.company_gate_enabled("A", "missing"))
        self.assertFalse(self.gates.company_gate_enabled(SimpleNamespace(), "missing"))
        self.frappe.db.exists.side_effect = lambda *args: False
        self.assertFalse(self.gates.company_gate_enabled("A", "missing"))

    def test_employee_and_project_company_resolution(self):
        self.set_company(enable_asset_custody_controls=1)
        for doc in (SimpleNamespace(employee="E"), SimpleNamespace(project="P")):
            self.assertTrue(self.gates.company_gate_enabled(doc, "enable_asset_custody_controls"))

    def test_procurement_inherits_global_but_child_gates_remain_off(self):
        self.set_company(enabled=0, enable_procurement_controls="Disabled", enforce_procurement_policy=1)
        doc = SimpleNamespace(company="A")
        self.assertTrue(self.gates.procurement_gate_enabled(doc))
        self.assertFalse(self.gates.procurement_gate_enabled(doc, "enforce_procurement_policy"))
        self.set_company(enable_procurement_controls="Use Global", enforce_procurement_policy=1)
        self.assertTrue(self.gates.procurement_gate_enabled(doc, "enforce_procurement_policy"))
        self.globals["qorg_enable_extended_procurement"] = 0
        self.assertFalse(self.gates.procurement_gate_enabled(doc, "enforce_procurement_policy"))

    def test_explicit_company_override_respects_standard_only(self):
        self.set_company(mode="Standard Only", rows=[self.row("design_system")])
        result = self.features.resolve_feature_state("A", "design_system")
        self.assertFalse(result["enabled"])
        self.assertEqual(result["operating_mode"], "Standard Only")
        self.assertEqual(result["source"], "Company Override")

    def test_portal_requires_full_mode_from_company_or_site(self):
        key = "procurement_portal"
        self.set_company(mode="Extensions", rows=[self.row(key)])
        self.assertFalse(self.features.resolve_feature_state("A", key)["enabled"])
        self.set_company(mode="Full Portal / Extended Cycle", rows=[self.row(key)])
        self.assertTrue(self.features.resolve_feature_state("A", key)["enabled"])
        self.company = None
        self.site = [self.row(key, mode="Extensions")]
        self.assertFalse(self.features.resolve_feature_state("A", key)["enabled"])
        self.site = [self.row(key, mode="Full Portal / Extended Cycle")]
        self.assertTrue(self.features.resolve_feature_state("A", key)["enabled"])

    def test_extensions_mode_allows_sufficient_feature(self):
        self.set_company(mode="Extensions", rows=[self.row("design_system")])
        self.assertTrue(self.features.resolve_feature_state("A", "design_system")["enabled"])

    def test_explicit_disabled_and_expired_still_inactive(self):
        key = "design_system"
        self.site = [self.row(key, mode="Extensions")]
        self.set_company(rows=[self.row(key, state="Disabled")])
        self.assertFalse(self.features.resolve_feature_state("A", key)["enabled"])
        self.set_company(rows=[self.row(key, end="2026-06-14")])
        self.assertFalse(self.features.resolve_feature_state("A", key)["enabled"])
        self.set_company(rows=[self.row(key, start="2026-06-15", end="2026-06-15")])
        self.assertTrue(self.features.resolve_feature_state("A", key)["enabled"])

    def test_inheritance_and_disabled_company_record(self):
        key = "design_system"
        self.site = [self.row(key, mode="Extensions")]
        self.set_company(rows=[self.row(key, state="Inherit")])
        self.assertTrue(self.features.resolve_feature_state("A", key)["enabled"])
        self.set_company(enabled=0, rows=[self.row(key, state="Disabled")])
        self.assertTrue(self.features.resolve_feature_state("A", key)["enabled"])
        self.assertFalse(self.features.resolve_feature_state("A", "not-real")["enabled"])

    def test_resolvers_agree_on_inheritance_and_explicit_zero(self):
        self.set_company(enable_procurement_controls="Use Global")
        params = dict(company="A", global_doctype="Buying Settings",
                      global_fieldname="qorg_enable_extended_procurement", default=0)
        self.assertEqual(self.effective.get_effective_setting("enable_procurement_controls", **params), 1)
        self.assertEqual(self.effective.get_company_effective_setting("enable_procurement_controls", **params), 1)
        self.assertEqual(self.effective.get_effective_setting("enable_procurement_controls", document_value=0, **params), 0)
        self.set_company(enable_procurement_controls="Enabled")
        self.assertTrue(self.effective.is_company_feature_enabled("enable_procurement_controls", "A"))

    def test_expired_inherited_override_does_not_change_site_mode_or_config(self):
        key = "design_system"
        site = self.row(key, mode="Extensions")
        site["configuration"] = '{"active":1}'
        company = self.row(key, state="Inherit", mode="Standard Only", end="2026-06-14")
        company["configuration"] = '{"active":0,"expired":1}'
        self.site = [site]
        self.set_company(rows=[company])
        result = self.features.resolve_feature_state("A", key)
        self.assertTrue(result["enabled"])
        self.assertEqual(result["operating_mode"], "Extensions")
        self.assertEqual(result["configuration"], {"active":1})

    def test_expired_explicit_and_site_config_not_returned(self):
        key = "design_system"
        row = self.row(key, end="2026-06-14")
        row["configuration"] = {"expired":1}
        self.set_company(rows=[row])
        self.assertEqual(self.features.resolve_feature_state("A",key)["configuration"], {})
        self.company = None
        self.site = [row]
        self.assertEqual(self.features.resolve_feature_state("A",key)["configuration"], {})

    def test_experience_returns_effective_operating_mode(self):
        self.set_company(mode="Extensions", rows=[self.row("design_system")])
        service = load(EXPERIENCE + ".service", "experience/service.py")
        result = service._resolve_source({"source": {"type": "feature_row", "key": "design_system"}}, "A")
        self.assertEqual(result["mode"], "Extensions")
        self.assertTrue(result["enabled"])


class EffortGraphTests(unittest.TestCase):
    def test_registry_uses_actual_doctype_and_child_metadata(self):
        registry = runpy.run_path(str(APP / "document_cycles/registry.py"))["CYCLE_REGISTRY"]["Workforce and Effort"]
        spec = next(n for n in registry["nodes"] if n["stage"] == "certification")
        self.assertEqual(spec["doctype"], "Monthly Effort Certification")
        self.assertNotIn("project_fields", spec)
        self.assertEqual(spec["date_fields"][0], "start_date")
        child = ("Monthly Effort Certification", "Monthly Effort Certification Detail", "project")
        self.assertIn(child, registry["child_seeds"])
        def fields(slug):
            path = APP / "doctype" / slug / (slug + ".json")
            return {field["fieldname"]: field for field in json.loads(path.read_text())["fields"]}
        self.assertEqual(fields("monthly_effort_certification")["details"]["options"], child[1])
        self.assertEqual(fields("monthly_effort_certification_detail")["project"]["options"], "Project")

    def test_graph_selects_only_project_and_readable_parents(self):
        frappe, utils = fake_frappe()
        parent = "Monthly Effort Certification"
        child = "Monthly Effort Certification Detail"
        frappe.db.exists.side_effect = lambda dt, name: name in (parent, child)
        frappe.has_permission.side_effect = lambda dt, ptype, name=None: dt == parent and name != "DENIED"
        frappe.get_meta = lambda dt: SimpleNamespace(fields=[SimpleNamespace(fieldname=f) for f in (
            ("project", "parent") if dt == child else ("start_date", "status", "company")
        )])
        rows = [
            ("PROJECT-A", "ALLOWED"), ("PROJECT-A", "DENIED"), ("PROJECT-B", "OTHER"),
            ("PROJECT-A", "ALLOWED"),
        ]
        frappe.get_all = Mock(side_effect=lambda dt, filters, **kw: [n for p, n in rows if p == filters["project"]])
        def get_list(dt, filters, **kw):
            self.assertEqual(dt, parent)
            self.assertEqual(set(filters["name"][1]), {"ALLOWED"})
            return [Record(name="ALLOWED", start_date="2026-06-01", docstatus=1, status="Approved", company="A")]
        frappe.get_list = Mock(side_effect=get_list)
        with patch.dict(sys.modules, {"frappe": frappe, "frappe.utils": utils}):
            load(CYCLES + ".permissions", "document_cycles/permissions.py")
            load(CYCLES + ".status", "document_cycles/status.py")
            registry = load(CYCLES + ".registry", "document_cycles/registry.py")
            engine = load(CYCLES + ".engine", "document_cycles/engine.py")
            graph = engine.build_registered_cycle("PROJECT-A", "Workforce and Effort", registry.CYCLE_REGISTRY["Workforce and Effort"])
        self.assertEqual(len(graph["nodes"]), 1)
        self.assertEqual(graph["nodes"][0]["id"], parent + "::ALLOWED")
        self.assertEqual(graph["nodes"][0]["date"], "2026-06-01")
        self.assertEqual(graph["nodes"][0]["stage"], "certification")


if __name__ == "__main__":
    unittest.main()
