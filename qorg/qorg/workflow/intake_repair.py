"""Repair only exact legacy app workflow templates, without changing approval gates."""
from __future__ import annotations

import frappe


def repair_template(name, doctype, field, states, transitions, intake):
    """Change only named preparatory transitions, never approval or docstatus.

    states: (state, docstatus, allow_edit); transitions:
    (source, action, target, allowed, condition). Custom workflow shapes,
    state-side effects, non-intake self-approval, and custom intake side-effects
    are deliberately preserved. Activation, routing and unrelated fields remain
    untouched. Run once during migration, not on every site boot.
    """
    if not frappe.db.exists("Workflow", name):
        return False
    doc = frappe.get_doc("Workflow", name)
    if doc.document_type != doctype or doc.workflow_state_field != field:
        return False
    expected_states = set(states)
    actual_states = {(r.state, int(r.doc_status), r.allow_edit) for r in doc.states}
    if (len(doc.states) != len(expected_states) or actual_states != expected_states
            or any(r.get("update_field") or r.get("update_value") for r in doc.states)):
        return False
    expected_routes = set(transitions)
    actual_routes = {(r.state, r.action, r.next_state, r.allowed, r.get("condition") or "")
                     for r in doc.transitions}
    if len(doc.transitions) != len(expected_routes) or actual_routes != expected_routes:
        return False
    status = {state: int(code) for state, code, _role in states}
    if any(status.get(source) != 0 or status.get(target) != 0
           for source, _action, target in intake):
        return False
    candidates = []
    for row in doc.transitions:
        key = (row.state, row.action, row.next_state)
        if key not in intake:
            if int(row.get("allow_self_approval") or 0):
                return False
            continue
        if (row.get("transition_tasks") or int(row.get("custom_apply_employee_signature") or 0)
                or row.get("custom_employee_signature_mapping_key")):
            return False
        if not int(row.get("allow_self_approval") or 0):
            candidates.append(row)
    if not candidates:
        return False
    for row in candidates:
        row.allow_self_approval = 1
    doc.save(ignore_permissions=True)
    frappe.clear_cache(doctype=doctype)
    return True
