"""Derive module counters and role snapshot from one attention collection."""
from __future__ import annotations

MODULE_PROVIDERS = {
    "management": (),
    "finance": ("budget_alerts",),
    "projects": ("project_deliverables", "project_activities"),
    "people": ("evaluation_assignments",),
    "procurement": ("workflow",),
}

SEVERITY_ORDER = ("critical", "overdue", "pending", "info")


def _counts(items: list[dict]) -> dict:
    return {severity: sum(1 for item in items if item.get("severity") == severity) for severity in SEVERITY_ORDER}


def build_module_counters(attention: dict, modules: list[dict]) -> dict:
    items = attention.get("all_items") or attention.get("items") or []
    counters = {}
    for module in modules:
        key = module.get("key")
        providers = MODULE_PROVIDERS.get(key, ())
        scoped = items if key == "management" else [item for item in items if item.get("provider") in providers]
        counts = _counts(scoped)
        counters[key] = {"total": len(scoped), "counts": counts}
    return counters


def build_role_snapshot(attention: dict, modules: list[dict]) -> list[dict]:
    counters = build_module_counters(attention, modules)
    cards = []
    for module in modules:
        key = module.get("key")
        counter = counters.get(key) or {}
        counts = counter.get("counts") or {}
        if not counter.get("total"):
            continue
        cards.append({
            "key": key,
            "label": module.get("label") or key,
            "value": counter["total"],
            "critical": counts.get("critical", 0),
            "overdue": counts.get("overdue", 0),
            "pending": counts.get("pending", 0),
            "workspace": module.get("workspace"),
        })
    return cards[:4]
