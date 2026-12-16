"""Safe page widget bindings; never execute provider_method from configuration."""
from __future__ import annotations

import frappe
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
        limit = max(1, min(50, int(widget.get("item_limit") or 5)))
        bound.append({
            "key": key, "label": widget["label"], "type": widget["type"],
            "sequence": widget.get("sequence", 9999),
            "state": "ready" if values else "empty",
            "items": values[:limit], "count": len(values),
            "refresh": widget.get("refresh"),
            "display_style": widget.get("display_style") or "List",
            "show_empty_state": bool(widget.get("show_empty_state", True)),
            "show_item_count": bool(widget.get("show_item_count", True)),
            "show_item_actions": bool(widget.get("show_item_actions", True)),
        })
    return sorted(bound, key=lambda w: (w["sequence"], w["key"]))


@frappe.whitelist()
def preview_widget(widget_key):
    """Read-only, current-user preview of approved page widgets; no configured Python is executed."""
    from qorg.qorg.experience.widget_registry import BUILTINS
    if frappe.session.user == 'Guest':
        frappe.throw('Sign in to preview widgets', frappe.PermissionError)
    if not frappe.has_permission('Widget Definition', 'read'):
        frappe.throw('Not permitted to preview widget configuration', frappe.PermissionError)
    if widget_key not in {'my_work_assignments', 'attention_center', 'executive_metrics'}:
        return {'status': 'unsupported', 'reason': 'This widget has no implemented page binding.'}
    definition = BUILTINS[widget_key]
    surface = 'executive-brief' if widget_key == 'executive_metrics' else 'my-work-center'
    result = {'status': 'available', 'widget_key': widget_key, 'placement': definition['placement'],
              'surface': surface, 'provider': definition['provider'], 'count': None,
              'valid_routes': None, 'duplicated_in_page': None}
    if widget_key == 'executive_metrics':
        result['status'] = 'configuration_only'
        result['reason'] = 'Executive metrics are shown in Executive Brief; preview live values on that page.'
        return result
    from qorg.qorg.experience.my_work import build_my_work
    work = build_my_work(user=frappe.session.user, limit=50)
    widget = next((w for w in work.get('widgets', []) if w.get('key') == widget_key), None)
    if not widget:
        result['status'] = 'not_visible'
        result['reason'] = 'Not enabled or not selected by the effective profile for this user.'
        return result
    items = widget.get('items') or []
    result['count'] = widget.get('count', len(items))
    result['valid_routes'] = sum(isinstance(i.get('route'), list) and
        len(i['route']) >= 2 and i['route'][0] in ('Form', 'List', 'query-report', 'Workspaces') for i in items)
    identities = {i.get('action_id') or (i.get('provider'), i.get('key')) for i in work.get('items', [])}
    result['duplicated_in_page'] = sum((i.get('action_id') or (i.get('provider'), i.get('key'))) in identities for i in items)
    result['status'] = 'ready' if items else 'empty'
    result['reason'] = ('Items already shown in the main work panels are suppressed in Additional Work Views.'
                        if result['duplicated_in_page'] else 'No duplicate items in the main panels.')
    return result
