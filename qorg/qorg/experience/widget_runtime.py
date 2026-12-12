"""Safe page widget bindings; never execute provider_method from configuration."""
from __future__ import annotations

from qorg.qorg.experience.widget_registry import resolve_widgets

SUPPORTED = {
    "my-work-center": {"my_work_assignments", "attention_center"},
    "executive-brief": {"executive_metrics", "attention_center"},
}


def allowed_page_widget_keys(surface, *, user, company=None, profile=None):
    """Resolved keys after profile visibility and allowlist enforcement."""
    return [w["widget_key"] for w in resolve_widgets(surface=surface, user=user,
            company=company, profile=profile) if w["widget_key"] in SUPPORTED.get(surface, set())]


def bind_page_widgets(surface, *, user, company=None, profile=None, data=None):
    """Bind approved registry keys to already permission-filtered page data."""
    data = data or {}
    widgets = resolve_widgets(surface=surface, user=user, company=company, profile=profile)
    bound = []
    for widget in widgets:
        key = widget["widget_key"]
        if key not in SUPPORTED.get(surface, set()):
            # Unknown and unimplemented providers are never invoked.
            continue
        if key == "executive_metrics":
            values = data.get("metrics") or []
        elif key == "my_work_assignments":
            values = [item for item in (data.get("items") or [])
                      if "todo" in item.get("source_providers", [item.get("provider")])]
        else:
            values = data.get("items") or []
        limit = max(1, min(50, int(widget.get("item_limit") or 50)))
        bound.append({
            "key": key, "label": widget["label"], "type": widget["type"],
            "sequence": widget.get("sequence", 9999),
            "state": "ready" if values else "empty",
            "items": values[:limit], "count": len(values),
            "refresh": widget.get("refresh"),
        })
    return sorted(bound, key=lambda w: (w["sequence"], w["key"]))
