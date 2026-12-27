import frappe

ORIGIN_FIELDS = ("project", "cost_center", "funding_agreement", "budget_line")

def explicit_origin(detail, allowed_destinations):
    reference = detail.get("additional_salary")
    if not reference or not frappe.db.exists("Additional Salary", reference):
        return []
    document = frappe.get_doc("Additional Salary", reference)
    values = {field: document.get(field) for field in ORIGIN_FIELDS if document.meta.has_field(field) and document.get(field)}
    project = values.get("project")
    if not project:
        return []
    allowed = next((row for row in allowed_destinations if row.get("project") == project), None)
    if not allowed:
        return []
    row = frappe._dict(allowed)
    for field, value in values.items():
        row[field] = value
    row.share = 100
    row.evidence_type = "Additional Salary"
    row.evidence_reference = reference
    return [row]

# The evidence label is not always a DocType, and the reference can be a
# composite string. Preserve the original audit fields; link only real,
# single source records through a separate native Dynamic Link.
EVIDENCE_DOCUMENT_TYPES = {
    "Additional Salary": "Additional Salary",
    "Workforce Funding Plan": "Workforce Funding Plan",
    "Funding Plan Residual": "Workforce Funding Plan",
    "Monthly Effort Certification": "Monthly Effort Certification",
    "Timesheet": "Timesheet",
    "Policy Fallback": "Payroll Cost Policy",
}


def evidence_document_link(destination):
    doctype = EVIDENCE_DOCUMENT_TYPES.get(destination.get("evidence_type"))
    reference = destination.get("evidence_reference")
    if doctype and reference and isinstance(reference, str) and "," not in reference and frappe.db.exists(doctype, reference):
        return {"evidence_document_type": doctype, "evidence_document": reference}
    return {}
