"""Source-level checks for the guarded identity and asset migration."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch, create_autospec
from types import SimpleNamespace
import importlib.util
import ast
import sys

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / "qorg/patches/v6_16/rename_professional_models.py"


def load(name, path, frappe):
    with patch.dict(sys.modules, {"frappe": frappe}):
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


class IdentityMigrationTests(TestCase):
    def setUp(self):
        self.frappe = Mock()
        self.frappe.throw.side_effect = ValueError
        # Match frappe/__init__.py in version-16, not the lower-level
        # model.rename_doc function. A permissive Mock hid the upgrade error.
        def native_rename(doctype, old, new, force=False, merge=False, *,
                          ignore_if_exists=False, show_alert=True, rebuild_search=True):
            return new
        self.frappe.rename_doc = create_autospec(native_rename, side_effect=native_rename)
        self.module = load("rename_models", PATCH, self.frappe)
        self.frappe.db.table_exists.return_value = False
        self.frappe.db.get_value.return_value = None

    def test_conflicting_source_and_target_fail_before_rename(self):
        own = SimpleNamespace(module="QOrg", custom=0, issingle=0, is_virtual=0)
        other = SimpleNamespace(module="Core", custom=0, issingle=0, is_virtual=0)
        old, new = self.module.MODEL_RENAMES[0]
        self.frappe.db.get_value.side_effect = lambda dt, name, *a, **k: {old: own, new: other}.get(name)
        with self.assertRaises(ValueError):
            self.module._preflight_models()
        self.frappe.rename_doc.assert_not_called()

    def test_orphan_target_table_blocks_rename(self):
        own = SimpleNamespace(module="QOrg", custom=0, issingle=0, is_virtual=0)
        old, new = self.module.MODEL_RENAMES[0]
        self.frappe.db.get_value.side_effect = lambda dt, name, *a, **k: own if name == old else None
        self.frappe.db.table_exists.side_effect = lambda name: name in (old, new)
        with self.assertRaises(ValueError):
            self.module._preflight_models()
        self.frappe.rename_doc.assert_not_called()

    def test_already_renamed_or_fresh_models_are_noop(self):
        self.assertEqual(self.module._preflight_models(), [])

    def test_native_single_rename_reparents_children(self):
        old, new = "Q Org Design System Settings", "Design System Settings"
        self.frappe.get_meta.return_value = SimpleNamespace(
            issingle=1, get_table_fields=lambda: [SimpleNamespace(options="Login Slide")])
        self.frappe.db.table_exists.return_value = True
        self.module._rename_model(old, new)
        self.frappe.rename_doc.assert_called_once_with(
            "DocType", old, new, force=True,
            rebuild_search=False, show_alert=False)
        self.frappe.db.set_value.assert_any_call("Login Slide", {"parent": old, "parenttype": new},
                                                "parent", new, update_modified=False)

    def test_record_rename_uses_public_v16_signature(self):
        self.frappe.conf = SimpleNamespace(get=lambda key: 0, developer_mode=0)
        self.frappe.db.exists.return_value = False
        with patch.object(self.module, "_preflight_models", return_value=[]), patch.object(
            self.module, "_preflight_records", return_value=[("Notification", "Legacy", "Current")]
        ):
            self.module.execute()
        self.frappe.rename_doc.assert_called_once_with(
            "Notification", "Legacy", "Current", force=True,
            rebuild_search=False, show_alert=False)

    def test_legacy_preset_uses_public_v16_signature(self):
        module = load("normalize_presets", PATCH.with_name("normalize_legacy_preset_records.py"), self.frappe)
        self.frappe.db.exists.side_effect = lambda dt, name: (
            (dt, name) in {("DocType", "Design Preset"), ("Design Preset", "QOrg Comfortable")}
        )
        module.execute()
        self.frappe.rename_doc.assert_called_once_with(
            "Design Preset", "QOrg Comfortable", "Comfortable", force=True,
            rebuild_search=False, show_alert=False)

    def test_older_numbering_assets_have_one_active_implementation(self):
        path = ROOT / "printing/provisioning.py"
        tree = ast.parse(path.read_text())
        assignment = next(n for n in tree.body if isinstance(n, ast.Assign)
                          and n.targets[0].id == "LEGACY_NUMBERING_ASSETS")
        func = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                    and n.name == "upgrade_numbering_asset_urls")
        ns = {}
        exec(compile(ast.Module(body=[assignment, func], type_ignores=[]), str(path), "exec"), ns)
        aliases = ns["LEGACY_NUMBERING_ASSETS"]
        for old, new in aliases.items():
            self.assertFalse((ROOT / "public" / old.removeprefix("/assets/qorg/")).exists())
            self.assertTrue((ROOT / "public" / new.removeprefix("/assets/qorg/")).exists())
            self.assertEqual(ns["upgrade_numbering_asset_urls"](old), new)
            self.assertEqual(ns["upgrade_numbering_asset_urls"](new), new)
