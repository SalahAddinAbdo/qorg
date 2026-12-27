from __future__ import annotations

import frappe

from qorg.qorg.enterprise_foundation.workflow_manager import ensure_managed_workflow


FINAL_DOCSTATUS = {
    "Project Closure": {"Closed": 1, "Cancelled": 2},
    "Project Change Request": {"Implemented": 1},
    "Project Compliance Deliverable": {"Completed": 1},
    "Project Beneficiary Plan": {"Finalized": 1},
}


def upgrade_project_workflows(workflows: dict, actions: tuple[str,...], ensure_state, ensure_action, role_map, transitions, version="1.0.0"):
    for state in sorted({x for spec in workflows.values() for x in spec["states"]}): ensure_state(state)
    for action in actions: ensure_action(action)
    mappings=role_map()
    results={}
    for dt,spec in workflows.items():
        if not frappe.db.exists("DocType",dt): continue
        roles=mappings.get(dt) or {"owner":"Projects User","reviewer":"Projects Manager","approver":"Projects Manager"}
        states=[]
        status_map=FINAL_DOCSTATUS.get(dt, {})
        for state in spec["states"]:
            role=roles["owner"] if state in ("Draft","Rejected") else (roles["reviewer"] if state in ("Submitted","Under Review") else roles["approver"])
            doc_status = status_map.get(state, 0)
            row = {"state": state, "doc_status": doc_status, "allow_edit": role}
            if dt == "Project Progress Update":
                row.update(update_field="status", update_value=state)
            states.append(row)
        active = int(frappe.db.get_value("Workflow", {"workflow_name": dt}, "is_active") or 0)
        definition={"workflow_name":dt,"document_type":dt,"is_active":active,"workflow_state_field":"workflow_state","send_email_alert":0,"states":states,"transitions":transitions(spec["states"],roles)}
        results[dt]=ensure_managed_workflow(definition, "1.2.0")
    frappe.clear_cache()
    return results
