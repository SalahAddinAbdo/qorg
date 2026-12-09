"""Static and runtime-safe audit helpers for QOrg native navigation metadata."""

from __future__ import annotations

import json
from pathlib import Path

import frappe

APP_ROOT = Path(__file__).resolve().parents[2]


def _json_files(kind: str):
    return sorted(APP_ROOT.glob(f"*/{kind}/*/*.json"))


def _load(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def audit_navigation_files():
    issues = []
    summary = {"sidebars": 0, "workspaces": 0, "sidebar_items": 0}
    seen = set()

    for path in _json_files("sidebar"):
        summary["sidebars"] += 1
        data = _load(path)
        identity = (data.get("app"), data.get("module"), data.get("name"))
        if identity in seen:
            issues.append({"code": "duplicate_sidebar", "path": str(path), "identity": identity})
        seen.add(identity)
        items = data.get("items") or []
        summary["sidebar_items"] += len(items)
        if not items or items[0].get("link_type") != "Workspace":
            issues.append({"code": "missing_workspace_home", "path": str(path)})
        section_open = True
        for index, item in enumerate(items):
            if item.get("type") == "Section Break":
                section_open = True
                continue
            if item.get("type") != "Link":
                issues.append({"code": "unsupported_item_type", "path": str(path), "index": index})
                continue
            if not item.get("label") or not item.get("link_type") or not item.get("link_to"):
                issues.append({"code": "incomplete_link", "path": str(path), "index": index})
            if item.get("link_type") == "Workspace" and index != 0:
                issues.append({"code": "secondary_workspace_link", "path": str(path), "index": index})

    workspace_names = set()
    for path in _json_files("workspace"):
        summary["workspaces"] += 1
        data = _load(path)
        name = data.get("name")
        if name in workspace_names:
            issues.append({"code": "duplicate_workspace", "path": str(path), "name": name})
        workspace_names.add(name)
        if data.get("app") != "qorg":
            issues.append({"code": "workspace_app_mismatch", "path": str(path)})
        if not data.get("module") or not data.get("label"):
            issues.append({"code": "workspace_identity_incomplete", "path": str(path)})

    for path in _json_files("sidebar"):
        data = _load(path)
        first = (data.get("items") or [{}])[0]
        if first.get("link_to") not in workspace_names:
            issues.append({"code": "workspace_target_missing", "path": str(path), "target": first.get("link_to")})

    return {"ok": not issues, "issues": issues, "summary": summary}


@frappe.whitelist()
def run():
    """Return source audit plus synchronized runtime metadata where available."""
    result = audit_navigation_files()
    result["runtime"] = {
        "workspaces": frappe.get_all(
            "Workspace",
            filters={"app": "qorg"},
            fields=["name", "label", "module", "app", "public", "is_hidden"],
            order_by="module, name",
        ) if frappe.db.exists("DocType", "Workspace") else [],
        "sidebar_doctypes": frappe.get_all(
            "DocType", filters={"name": ["like", "%Sidebar%"]}, pluck="name", order_by="name"
        ),
    }
    return result
