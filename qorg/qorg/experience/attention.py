"""Typed, permission-aware attention provider framework for QOrg surfaces."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import frappe

Provider = Callable[[dict], list[dict]]

@dataclass(frozen=True)
class ProviderDefinition:
    key: str
    label: str
    handler: Provider
    feature_key: str | None = None
    default_limit: int = 6

_PROVIDERS: dict[str, ProviderDefinition] = {}


def register_provider(*, key: str, label: str, feature_key: str | None = None, default_limit: int = 6):
    def decorator(handler: Provider):
        if key in _PROVIDERS:
            raise RuntimeError(f"Duplicate attention provider: {key}")
        _PROVIDERS[key] = ProviderDefinition(key, label, handler, feature_key, default_limit)
        return handler
    return decorator


def get_provider_registry() -> dict[str, ProviderDefinition]:
    return dict(_PROVIDERS)


def normalize_item(provider: ProviderDefinition, raw: dict) -> dict:
    severity = raw.get("severity") if raw.get("severity") in {"critical", "overdue", "pending", "info"} else "info"
    return {
        "key": str(raw.get("key") or ""),
        "provider": provider.key,
        "action_id": f"{provider.key}:{raw.get('key') or ''}",
        "provider_label": provider.label,
        "label": str(raw.get("label") or provider.label),
        "description": str(raw.get("description") or ""),
        "severity": severity,
        "due_date": raw.get("due_date"),
        "route": raw.get("route") if isinstance(raw.get("route"), list) else None,
        "assignee": raw.get("assignee"),
        "assignment_known": bool(raw.get("assignment_known")),
        "assignment_priority": int(raw.get("assignment_priority") or 0),
        "action_kind": raw.get("action_kind") or ("review" if provider.key == "workflow" else "open"),
    }


def collect_attention(context: dict, provider_config: list[dict] | list[str] | None = None, limit: int = 12) -> dict:
    selected = list(_PROVIDERS) if provider_config is None else provider_config
    items, diagnostics = [], []
    for selected_item in selected:
        config = selected_item if isinstance(selected_item, dict) else {"key": selected_item}
        key = config.get("key")
        definition = _PROVIDERS.get(key)
        if not definition:
            diagnostics.append({"provider": key, "provider_label": key or "Unknown", "status": "unknown", "message": "Provider is not registered."})
            continue
        try:
            if definition.feature_key:
                from qorg.qorg.experience.service import resolve_experience_feature
                feature = resolve_experience_feature(definition.feature_key, context.get("company"))
                if not feature.get("enabled"):
                    diagnostics.append({"provider": key, "provider_label": definition.label, "status": "feature_disabled", "message": "Related feature is disabled."})
                    continue
            provider_limit = max(1, min(int(config.get("limit") or definition.default_limit), 50))
            rows = definition.handler({**context, "limit": provider_limit}) or []
            normalized = [normalize_item(definition, row) for row in rows]
            severity_order = {"critical": 0, "overdue": 1, "pending": 2, "info": 3}
            normalized.sort(key=lambda row: (severity_order[row["severity"]], str(row.get("due_date") or "9999-12-31"), row["label"]))
            items.extend(normalized if context.get("complete") else normalized[:provider_limit])
            diagnostics.append({
                "provider": key,
                "provider_label": definition.label,
                "status": "ok" if rows else "empty",
                "item_count": len(rows) if context.get("complete") else min(len(rows), provider_limit),
                "candidate_count": len(rows), "item_limit": provider_limit, "truncated": not context.get("complete") and len(rows) > provider_limit,
                "message": "Items loaded." if rows else "No matching items.",
            })
        except (frappe.DoesNotExistError, frappe.PermissionError):
            diagnostics.append({"provider": key, "provider_label": definition.label, "status": "restricted", "message": "Provider is unavailable or restricted for this user."})
        except Exception:
            frappe.log_error(frappe.get_traceback(), f"QOrg Attention Provider: {key}")
            diagnostics.append({"provider": key, "provider_label": definition.label, "status": "error", "message": "Provider could not be loaded."})
    deduped = {}
    for item in items:
        route = item.get("route") or []
        # Full work queues count unique underlying documents once; preserve
        # all matching categories and available actions on that record.
        identity = ((item["provider"], item["key"]) if item["provider"] in ("workflow", "todo") and not context.get("complete")
                    else tuple(route) if route else (item["provider"], item["key"]))
        current = deduped.get(identity)
        rank = {"critical": 0, "overdue": 1, "pending": 2, "info": 3}
        if current:
            sources = sorted(set(current.get("source_providers", [current["provider"]])) | {item["provider"]})
            actions = sorted(set(current.get("available_action_kinds", [current["action_kind"]])) | {item["action_kind"]})
            assignment = max((current, item), key=lambda row: (row.get("assignment_priority", 0), bool(row.get("assignee"))))
            assignment_fields = {key: assignment.get(key) for key in ("assignee", "assignment_known", "assignment_priority")}
            if rank[item["severity"]] < rank[current["severity"]]:
                item["source_providers"] = sources
                item["available_action_kinds"] = actions
                item.update(assignment_fields)
                deduped[identity] = item
            else:
                current["source_providers"] = sources
                current["available_action_kinds"] = actions
                current.update(assignment_fields)
        else:
            item["source_providers"] = [item["provider"]]
            item["available_action_kinds"] = [item["action_kind"]]
            deduped[identity] = item
    items = list(deduped.values())
    rank = {"critical": 0, "overdue": 1, "pending": 2, "info": 3}
    items.sort(key=lambda row: (rank[row["severity"]], str(row.get("due_date") or "9999-12-31"), row["label"]))
    visible = items[: max(0, int(limit or 0))]
    counts = {name: sum(1 for row in items if row["severity"] == name) for name in rank}
    provider_counts = {key: sum(1 for row in items if key in row.get("source_providers", [row["provider"]])) for key in _PROVIDERS}
    return {"total": len(items), "visible": len(visible), "counts": counts, "provider_counts": provider_counts, "all_items": items, "items": visible, "diagnostics": diagnostics}
