from __future__ import annotations

import json
import sys
from pathlib import Path

import frappe
from packaging.version import Version, InvalidVersion

from qorg.qorg.experience.registry import validate_registry
from qorg.qorg.experience.attention import get_provider_registry
from qorg.qorg.experience import attention_providers  # noqa: F401
from qorg.run_experience_metadata_audit import audit as audit_metadata

REQUIRED_DOCTYPES = (
    "Experience Settings", "Experience Profile", "Experience Profile Role",
    "Experience Profile User", "Experience Profile Module", "Experience Profile Provider",
)


def _minimum_versions():
    path = Path(frappe.get_app_path("qorg", "qorg", "design_system", "compatibility.json"))
    if not path.exists(): return {}
    return json.loads(path.read_text()).get("minimum_versions") or {}


def _installed_version(app):
    try: return frappe.get_attr(f"{app}.__version__")
    except Exception:
        try: return frappe.get_app_version(app)
        except Exception: return None


def _version_results():
    results = {}
    for app, required in _minimum_versions().items():
        installed = _installed_version(app)
        try: ok = bool(installed) and Version(str(installed)) >= Version(str(required)) and Version(str(installed)).major == 16
        except InvalidVersion: ok = False
        results[app] = {"installed": installed, "required": required, "ok": ok}
    return results


def run():
    versions = _version_results()
    results = {
        "registry_issues": validate_registry(),
        "missing_doctypes": [dt for dt in REQUIRED_DOCTYPES if not frappe.db.exists("DocType", dt)],
        "providers": sorted(get_provider_registry()),
        "settings_enabled": bool(frappe.db.get_single_value("Experience Settings", "enabled")) if frappe.db.exists("DocType", "Experience Settings") else False,
        "metadata_issues": audit_metadata(),
        "versions": versions,
        "version_issues": [app for app, row in versions.items() if not row["ok"]],
    }
    results["ok"] = not results["registry_issues"] and not results["missing_doctypes"] and not results["metadata_issues"] and not results["version_issues"]
    print(json.dumps(results, indent=2, default=str))
    return 0 if results["ok"] else 1


if __name__ == "__main__": sys.exit(run())
