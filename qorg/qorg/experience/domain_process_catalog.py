"""Auditable domain process catalog grounded in shipped QOrg DocTypes."""
from copy import deepcopy
import frappe
from qorg.qorg.experience.generic_journeys import GENERIC_JOURNEY_REGISTRY, CONTRACT_VERSION

@frappe.whitelist()
def run():
    frappe.only_for("System Manager")
    journeys=[]; missing=[]
    for key,definition in GENERIC_JOURNEY_REGISTRY.items():
        stages=[]
        for stage in definition["stages"]:
            exists=bool(frappe.db.exists("DocType",stage["doctype"]))
            row={**stage,"exists":exists}
            stages.append(row)
            if not exists:missing.append({"journey":key,"stage":stage["key"],"doctype":stage["doctype"]})
        journeys.append({"key":key,"label":definition["label"],"stages":stages})
    return {"contract_version":CONTRACT_VERSION,"journeys":journeys,"missing_doctypes":missing,"ok":not missing}
