"""Maintain native Asset Movement and QOrg custody references atomically."""
import frappe
from frappe import _
from frappe.utils import getdate, nowdate

ACTIVE = ("Active", "Return Due", "Overdue")
OPEN = ACTIVE + ("Pending Handover", "Damage Review", "Loss Review")


def validate_issue(doc):
    asset = frappe.get_doc("Asset", doc.asset)
    asset.check_permission("read")
    if asset.docstatus != 1 or asset.get("status") in {"Sold", "Scrapped", "Cancelled", "Disposed", "Capitalized"}:
        frappe.throw(_("Custody requires a submitted Asset that is available for movement."))
    if asset.company != doc.company:
        frappe.throw(_("Custody Company must match the Asset."))
    if frappe.db.exists("Asset Custody", {"asset":doc.asset,"name":["!=",doc.name or ""],"docstatus":1,"custody_status":["in",OPEN]}):
        frappe.throw(_("The Asset already has an active submitted custody."))
    if doc.asset_movement:
        movement = frappe.get_doc("Asset Movement", doc.asset_movement)
        movement.check_permission("read")
        if movement.docstatus != 1 or movement.company != doc.company or movement.purpose == "Receipt":
            frappe.throw(_("Select a submitted issue movement for the same Company."))
        matches = [row for row in movement.assets if row.asset == doc.asset]
        if len(matches) != 1 or len(movement.assets) != 1:
            frappe.throw(_("Custody must match the single Asset in the issue movement."))
        if doc.custody_type == "Employee Custody" and not doc.custodian:
            frappe.throw(_("Employee Custody requires a custodian."))
        if doc.custodian != (asset.get("custodian") or None):
            if doc.custodian or asset.get("custodian"):
                frappe.throw(_("Custodian must match the current native Asset custodian."))
        if matches[0].get("to_employee") and matches[0].to_employee != doc.custodian:
            frappe.throw(_("Custodian must match the issue movement recipient."))
        if doc.location and doc.location != asset.get("location"):
            frappe.throw(_("Custody Location must match the current native Asset location."))
        if not doc.location:
            doc.location = asset.get("location")


def link_issue(doc, active):
    if not doc.asset_movement:
        return
    frappe.db.get_value("Asset Movement", doc.asset_movement, "name", for_update=True)
    linked = frappe.db.get_value("Asset Movement", doc.asset_movement, "custom_asset_custody")
    if active and linked and linked != doc.name:
        frappe.throw(_("The issue movement already has linked custody."))
    if active or linked == doc.name:
        frappe.db.set_value("Asset Movement", doc.asset_movement, "custom_asset_custody", doc.name if active else None, update_modified=False)


def _return_custody(movement):
    if movement.get("purpose") != "Receipt" or not movement.get("custom_asset_custody"):
        return None
    custody = frappe.get_doc("Asset Custody", movement.custom_asset_custody)
    if custody.docstatus != 1 or custody.company != movement.company or custody.asset_movement != movement.get("custom_return_against_movement"):
        frappe.throw(_("Return movement must match the submitted custody and its issue movement."))
    if len(movement.assets) != 1 or movement.assets[0].asset != custody.asset:
        frappe.throw(_("Return movement must contain exactly the Asset in custody."))
    if (movement.assets[0].get("from_employee") or None) != (custody.custodian or None):
        frappe.throw(_("Return movement must identify the current custodian."))
    if movement.assets[0].get("to_employee"):
        frappe.throw(_("Return the Asset to a Location without assigning another Employee; create the next custody separately."))
    return custody


def validate_return(movement, method=None):
    custody = _return_custody(movement)
    if custody:
        if custody.custody_status not in ACTIVE or custody.get("return_movement"):
            frappe.throw(_("This custody is not open for return."))
        asset = frappe.get_doc("Asset", custody.asset)
        if (asset.get("custodian") or None) != (custody.custodian or None):
            frappe.throw(_("The native Asset custodian no longer matches this custody."))


def guard_active_custody_movement(movement, method=None):
    """Native movements cannot silently overwrite an open custody."""
    if method == "before_submit":
        for asset in sorted({row.asset for row in movement.assets}):
            frappe.db.get_value("Asset", asset, "name", for_update=True)
    returned = _return_custody(movement)
    for row in movement.assets:
        active = frappe.db.get_value("Asset Custody", {"asset": row.asset, "docstatus": 1,
            "custody_status": ["in", OPEN]}, "name")
        if not active:
            continue
        if returned and returned.name == active:
            continue
        # A pure location transfer leaves the original custody and custodian intact.
        if movement.purpose == "Transfer" and not row.get("to_employee"):
            continue
        frappe.throw(_("Asset {0} has active custody {1}. Use its Return action before another issue or receipt.").format(row.asset, active))


def submit_return(movement, method=None):
    if not movement.get("custom_asset_custody") or movement.get("purpose") != "Receipt":
        return
    frappe.db.get_value("Asset Custody", movement.custom_asset_custody, "name", for_update=True)
    custody = _return_custody(movement)
    if custody.custody_status not in ACTIVE or custody.get("return_movement"):
        frappe.throw(_("This custody is not open for return."))
    frappe.db.set_value("Asset Custody", custody.name, {"return_movement": movement.name, "custody_status": "Returned", "actual_return_date": getdate(movement.transaction_date)}, update_modified=False)
    from .asset_control import sync_asset_custody
    sync_asset_custody(custody, False, returned=True)


def guard_cancel_movement(movement, method=None):
    if method == "before_cancel":
        for asset in sorted({row.asset for row in movement.assets}):
            frappe.db.get_value("Asset", asset, "name", for_update=True)
    custody = _return_custody(movement)
    if not custody:
        if frappe.db.exists("Asset Custody", {"asset_movement": movement.name, "docstatus": 1}):
            frappe.throw(_("Cancel the linked custody before cancelling its issue movement."))
        # Cancelling an old native issue/receipt can change the current custodian.
        if movement.purpose != "Transfer" or any(row.get("to_employee") for row in movement.assets):
            for row in movement.assets:
                if frappe.db.exists("Asset Custody", {"asset": row.asset, "docstatus": 1, "custody_status": ["in", OPEN]}):
                    frappe.throw(_("Resolve the current Asset custody before cancelling an earlier movement."))
        return
    if custody.get("return_movement") != movement.name:
        frappe.throw(_("The return movement does not match the custody return record."))
    if custody.custody_status != "Returned":
        frappe.throw(_("Resolve subsequent custody closeout events before cancelling the return."))
    if frappe.db.exists("Asset Custody", {"asset": custody.asset, "name": ["!=", custody.name], "docstatus": 1, "custody_status": ["in", OPEN]}):
        frappe.throw(_("Cancel the subsequent Asset custody before cancelling this return."))


def cancel_return(movement, method=None):
    custody = _return_custody(movement)
    if not custody:
        return
    guard_cancel_movement(movement)
    status = "Overdue" if custody.expected_return_date and getdate(custody.expected_return_date) < getdate(nowdate()) else "Active"
    frappe.db.set_value("Asset Custody", custody.name, {"return_movement": None, "custody_status": status, "actual_return_date": None}, update_modified=False)
    from .asset_control import sync_asset_custody
    custody.custody_status = status
    sync_asset_custody(custody, True)
