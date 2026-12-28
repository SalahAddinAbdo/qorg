from __future__ import annotations
from frappe import _
import hashlib,json,frappe
from frappe.permissions import get_rights
from frappe.utils import now_datetime
from qorg.qorg.enterprise_foundation.constants import CONFIGURATION_VERSION, CRITICAL_DOCTYPES, MODEL_POLICIES
from qorg.qorg.doctype.managed_configuration_state.managed_configuration_state import managed_state_write
MODEL_PREFIX="Model Policy::"; ACTION_PREFIX="Model Action Policy::"
WRITE_RIGHTS={"write","create","delete","submit","cancel","amend","import","share"}
ALL_RIGHTS={"select","read","write","create","delete","submit","cancel","amend","print","email","report","import","export","share"}
READ_ONLY={"Read Only","Feature Disabled","Deprecated"}
def _state(key): return frappe.get_doc("Managed Configuration State",key) if frappe.db.exists("Managed Configuration State",key) else None
def _hash(v): return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),default=str).encode()).hexdigest()
def _payload(row):
 out={"role":row.role,"permlevel":int(row.permlevel or 0),"if_owner":int(row.if_owner or 0)}
 for right in set(get_rights(row.parent))|ALL_RIGHTS:
  if hasattr(row,right): out[right]=int(getattr(row,right) or 0)
 return out
def _snapshot(dt):
 custom=frappe.get_all("Custom DocPerm",filters={"parent":dt},pluck="name",order_by="idx asc")
 if custom:return {"source":"Custom DocPerm","rows":[_payload(frappe.get_doc("Custom DocPerm",n)) for n in custom]}
 standard=frappe.get_all("DocPerm",filters={"parent":dt},pluck="name",order_by="idx asc")
 return {"source":"DocPerm","rows":[_payload(frappe.get_doc("DocPerm",n)) for n in standard]}
def _save(key,details):
 doc=_state(key) or frappe.new_doc("Managed Configuration State"); doc.component_type="Other"; doc.component_key=key; doc.managed_version=CONFIGURATION_VERSION; doc.applied_fingerprint=_hash(details); doc.last_seen_fingerprint=details.get("policy",""); doc.management_status="Managed"; doc.last_checked_on=now_datetime(); doc.details=json.dumps(details,sort_keys=True); doc.flags.ignore_permissions=True;
 with managed_state_write(): doc.save()
def _policy_rows(rows, policy, allow_print=1, allow_email=1, legacy=False):
    result = []
    for base in rows:
        values = dict(base)
        if policy in READ_ONLY:
            for right in WRITE_RIGHTS:
                values[right] = 0
            for right, allow in (("print", allow_print), ("email", allow_email)):
                values[right] = int(bool(allow) and (legacy or bool(base.get(right))))
        elif policy == "Restricted":
            for right in ALL_RIGHTS | (set(values) - {"role", "permlevel", "if_owner"}):
                values[right] = 0
        result.append(values)
    return result


def _replace(dt, rows):
    frappe.db.delete("Custom DocPerm", {"parent": dt})
    for idx, base in enumerate(rows, start=1):
        values = dict(base)
        values.update({"doctype": "Custom DocPerm", "parent": dt,
                       "parenttype": "DocType", "parentfield": "permissions", "idx": idx})
        frappe.get_doc(values).insert(ignore_permissions=True)


def _canonical(snapshot):
    rows = [{k: v for k, v in row.items() if v or k in ("role", "permlevel", "if_owner")}
            for row in snapshot.get("rows", [])]
    return {"source": snapshot.get("source"),
            "rows": sorted(rows, key=lambda row: json.dumps(row, sort_keys=True))}


def _assert_not_drifted(dt, details):
    current = _canonical(_snapshot(dt))
    applied = details.get("applied_permissions")
    if applied is not None:
        candidates = [applied]
    else:
        # Recognize only exact outputs of the previous implementation. Do not
        # overwrite independent changes made through Role Permission Manager.
        original = details.get("snapshot", {}).get("rows", [])
        policy = details.get("policy")
        candidates = [{"source": "Custom DocPerm", "rows": _policy_rows(original, policy, p, e, legacy=True)}
                      for p in (0, 1) for e in (0, 1)] if original and policy in READ_ONLY | {"Restricted"} else []
    if not any(_canonical(candidate) == current for candidate in candidates):
        frappe.throw(_("Role permissions for {0} changed outside the managed policy. Review the existing policy and permission snapshot before applying or restoring.").format(dt))


def _validate_target(dt):
    if frappe.session.user != "Administrator":
        frappe.throw(_("Only Administrator can apply model policies."), frappe.PermissionError)
    # Local import avoids the registry's existing import of this module.
    from qorg.qorg.enterprise_foundation.model_registry import EXCLUDED_DOCTYPES
    protected = {"Managed Configuration State", "Feature Control Center", "Model Control Entry", "Interface Control Entry", "Configuration Audit Result", "User Permission", "Role Profile", "Workflow Transition Task", "Workflow Transition", "Workflow Document State"}
    if dt in CRITICAL_DOCTYPES or dt in EXCLUDED_DOCTYPES or dt in protected or not frappe.db.exists("DocType", dt):
        frappe.throw(_("This DocType cannot be managed by model policies."), frappe.PermissionError)
    if frappe.get_meta(dt).istable:
        frappe.throw(_("Child table permissions are governed by their parent."))


def _flag(value):
    return int(str(value).lower() in ("1", "true"))


def apply_model_policy(dt, policy, allow_print=1, allow_email=1):
    _validate_target(dt)
    if policy not in MODEL_POLICIES:
        frappe.throw(_("Unsupported model policy: {0}").format(policy))
    key = MODEL_PREFIX + dt
    state = _state(key)
    details = (frappe.parse_json(state.details) or {}) if state else {}
    if state:
        _assert_not_drifted(dt, details)
    if policy in ("Enabled", "Hidden from Navigation"):
        if state:
            snap = details.get("snapshot") or {}
            if not snap.get("rows") or snap.get("source") not in ("DocPerm", "Custom DocPerm"):
                frappe.throw(_("Original permission snapshot is invalid."))
            if snap["source"] == "Custom DocPerm":
                _replace(dt, snap["rows"])
            else:
                frappe.db.delete("Custom DocPerm", {"parent": dt})
            with managed_state_write():
                frappe.delete_doc("Managed Configuration State", state.name, ignore_permissions=True, force=True)
        frappe.clear_cache(doctype=dt)
        return policy
    snap = details.get("snapshot") if state else _snapshot(dt)
    if not snap or not snap.get("rows"):
        frappe.throw(_("{0} has no role permissions to manage safely.").format(dt))
    _replace(dt, _policy_rows(snap["rows"], policy, _flag(allow_print), _flag(allow_email)))
    _save(key, {"doctype": dt, "policy": policy, "snapshot": snap, "applied_permissions": _snapshot(dt)})
    frappe.clear_cache(doctype=dt)
    return policy


def apply_action_policy(dt, policy, allow_print=1, allow_email=1, allow_comments=1, allow_attachments=1):
    _validate_target(dt)
    if policy not in {"Standard", "View Only"}:
        frappe.throw(_("Unsupported action policy: {0}").format(policy))
    key = ACTION_PREFIX + dt
    if policy == "Standard":
        if frappe.db.exists("Managed Configuration State", key):
            with managed_state_write():
                frappe.delete_doc("Managed Configuration State", key, ignore_permissions=True, force=True)
        return policy
    _save(key, {"doctype": dt, "policy": policy, "allow_print": _flag(allow_print),
                "allow_email": _flag(allow_email), "allow_comments": _flag(allow_comments),
                "allow_attachments": _flag(allow_attachments)})
    return policy


def _active(prefix):
 out={}
 for row in frappe.get_all("Managed Configuration State",filters={"component_key":("like",prefix+"%")},fields=["component_key","details"]):
  details=frappe.parse_json(row.details) or {}; dt=details.get("doctype") or row.component_key.removeprefix(prefix); out[dt]=details
 return out
def active_native_policies(): return {k:v.get("policy") for k,v in _active(MODEL_PREFIX).items() if v.get("policy")}
def active_action_policies(): return {k:{"policy":v.get("policy","Standard"),"allow_print":int(v.get("allow_print",1)),"allow_email":int(v.get("allow_email",1)),"allow_comments":int(v.get("allow_comments",1)),"allow_attachments":int(v.get("allow_attachments",1))} for k,v in _active(ACTION_PREFIX).items()}
