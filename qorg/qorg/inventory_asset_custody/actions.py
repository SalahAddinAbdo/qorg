import frappe
from frappe import _
from frappe.utils import flt
from qorg.qorg.inventory_asset_custody.handover_service import EPSILON
def _email(template, recipient, reference_doctype, reference_name, context):
    if not recipient:
        frappe.throw(_("Recipient email is required."))
    document = frappe.get_doc(reference_doctype, reference_name)
    template_doc = frappe.get_doc("Email Template", template)
    body_field = "response" if template_doc.meta.has_field("response") else "response_html"
    context.update({
        "doc": document,
        "name": reference_name,
        "record_url": frappe.utils.get_url_to_form(reference_doctype, reference_name),
    })
    frappe.sendmail(
        recipients=[recipient],
        subject=frappe.render_template(template_doc.subject, context),
        message=frappe.render_template(template_doc.get(body_field) or "", context),
        reference_doctype=reference_doctype,
        reference_name=reference_name,
    )

@frappe.whitelist()
def make_stock_handover(stock_entry):
 
 if not frappe.has_permission('Stock Handover','create'):
  frappe.throw(_('Not permitted to create Stock Handover.'),frappe.PermissionError)
 se=frappe.get_doc('Stock Entry',stock_entry);se.check_permission('read')
 if se.docstatus!=1 or se.purpose not in ('Material Issue','Material Transfer'):frappe.throw(_('Select a submitted Material Issue or Material Transfer.'))
 existing=frappe.db.get_value('Stock Handover',{'stock_entry':se.name,'docstatus':['<',2]},'name')
 if existing:
  doc=frappe.get_doc('Stock Handover',existing);doc.check_permission('read');return doc
 doc=frappe.new_doc('Stock Handover');doc.stock_entry=se.name;doc.run_method('before_validate');return doc
@frappe.whitelist()
def make_asset_custody(asset_movement):
 
 if not frappe.has_permission('Asset Custody','create'):
  frappe.throw(_('Not permitted to create Asset Custody.'),frappe.PermissionError)
 am=frappe.get_doc('Asset Movement',asset_movement);am.check_permission('read')
 if am.docstatus!=1:frappe.throw(_('Asset Movement must be submitted.'))
 if am.purpose=='Receipt':frappe.throw(_('A receipt movement cannot create a new custody.'))
 existing=frappe.db.get_value('Asset Custody',{'asset_movement':am.name,'docstatus':['<',2]},'name')
 if existing:
  doc=frappe.get_doc('Asset Custody',existing);doc.check_permission('read');return doc
 if len(am.assets)!=1:frappe.throw(_('Create custody from a single-Asset Movement. Use separate movements for individually tracked custody.'))
 r=am.assets[0];asset=frappe.get_doc('Asset',r.asset);asset.check_permission('read')
 doc=frappe.new_doc('Asset Custody');doc.company=am.company;doc.asset_movement=am.name;doc.asset=r.asset
 doc.custodian=asset.get('custodian');doc.custody_type='Employee Custody' if doc.custodian else 'Location Custody'
 doc.location=asset.get('location');doc.issue_date=am.transaction_date
 doc.expected_return_date=am.get('custom_expected_return_date')
 return doc
@frappe.whitelist()
def make_asset_return(name):
 if not frappe.has_permission('Asset Movement','create'):frappe.throw(_('Not permitted to create Asset Movement.'),frappe.PermissionError)
 c=frappe.get_doc('Asset Custody',name);c.check_permission('read')
 if c.docstatus!=1 or c.custody_status not in ('Active','Return Due','Overdue'):frappe.throw(_('Only active submitted custody can be returned.'))
 existing=frappe.db.get_value('Asset Movement',{'custom_asset_custody':c.name,'custom_return_against_movement':c.asset_movement,'docstatus':['<',2],'purpose':'Receipt'},'name')
 if existing:
  doc=frappe.get_doc('Asset Movement',existing);doc.check_permission('read');return doc
 doc=frappe.new_doc('Asset Movement');doc.company=c.company;doc.purpose='Receipt';doc.custom_asset_custody=c.name;doc.custom_return_against_movement=c.asset_movement;asset=frappe.get_doc('Asset',c.asset);asset.check_permission('read')
 doc.append('assets',{'asset':c.asset,'source_location':asset.get('location'),'from_employee':c.custodian});return doc
@frappe.whitelist()
def make_incident(source_doctype, source_name):
    if not frappe.has_permission("Asset Incident", "create"):
        frappe.throw(_("Not permitted to create Asset Incident."), frappe.PermissionError)
    if source_doctype not in ("Stock Handover", "Asset Custody"):
        frappe.throw(_("Unsupported incident source."))
    src = frappe.get_doc(source_doctype, source_name)
    src.check_permission("read")
    if source_doctype == "Stock Handover":
        # A saved draft in Discrepancy Review is a legitimate source; do not
        # require submission just to investigate an open discrepancy.
        if src.docstatus == 2 or src.discrepancy_status != "Open":
            frappe.throw(_("Only stock handovers with an open discrepancy can create an incident."))
    elif src.docstatus != 1 or not src.difference_found:
        frappe.throw(_("Only submitted asset custody with a recorded difference can create an incident."))

    doc = frappe.new_doc("Asset Incident")
    doc.company = src.company
    doc.project = src.get("project")
    if source_doctype == "Stock Handover":
        doc.stock_handover = src.name
        doc.stock_entry = src.stock_entry
        doc.incident_type = "Transit Shortage"
        differences = []
        for row in src.get("items") or []:
            shortage = max(flt(row.issued_qty) - flt(row.delivered_qty), 0) + flt(row.short_qty)
            damaged, rejected = flt(row.damaged_qty), flt(row.rejected_qty)
            if shortage > EPSILON or damaged > EPSILON or rejected > EPSILON:
                differences.append((row.item_code, shortage, damaged, rejected))
        # One incident has one Item/Asset. Never guess a row or combine
        # quantities of different items when the handover has several differences.
        if len(differences) == 1:
            item, shortage, damaged, rejected = differences[0]
            doc.item_code = item
            doc.quantity = shortage + damaged + rejected
            if shortage <= EPSILON and damaged > EPSILON and rejected <= EPSILON:
                doc.incident_type = "Damage"
        else:
            doc.quantity = None
    else:
        doc.asset_custody = src.name
        doc.asset = src.asset
        doc.responsible_person = src.custodian
        doc.incident_type = "Custody Damage"
    return doc


@frappe.whitelist()
def make_asset_repair(name):
    if not frappe.has_permission("Asset Repair", "create"):
        frappe.throw(_("Not permitted to create Asset Repair."), frappe.PermissionError)
    incident = frappe.get_doc("Asset Incident", name)
    incident.check_permission("read")
    if incident.docstatus == 2 or not incident.asset or incident.decision != "Repair":
        frappe.throw(_("Only an active asset incident with a Repair decision can create an Asset Repair."))
    # If the user already linked a repair, open it rather than creating another.
    if incident.asset_repair:
        repair = frappe.get_doc("Asset Repair", incident.asset_repair)
        repair.check_permission("read")
        if repair.docstatus != 2:
            if repair.asset != incident.asset or repair.company != incident.company:
                frappe.throw(_("The linked Asset Repair belongs to another asset or company."))
            if repair.get("custom_asset_incident") not in (None, "", incident.name):
                frappe.throw(_("The incident already has an active Asset Repair."))
            return repair
    doc = frappe.new_doc("Asset Repair")
    doc.asset = incident.asset
    doc.custom_asset_incident = incident.name
    doc.company = incident.company
    doc.failure_date = incident.incident_date
    return doc


@frappe.whitelist(methods=["POST"])
def send_handover_email(name):
 d=frappe.get_doc('Stock Handover',name);d.check_permission('email');recipient=d.external_recipient_email or frappe.db.get_value('User',d.recipient_user,'email') or frappe.db.get_value('Employee',d.recipient_employee,'company_email');_email('Stock Handover Notice',recipient,d.doctype,d.name,d.as_dict())
@frappe.whitelist(methods=["POST"])
def send_custody_email(name):
 d=frappe.get_doc('Asset Custody',name);d.check_permission('email');recipient=frappe.db.get_value('Employee',d.custodian,'company_email') or frappe.db.get_value('Employee',d.custodian,'personal_email');_email('Asset Custody Notice',recipient,d.doctype,d.name,d.as_dict())
@frappe.whitelist(methods=["POST"])
def send_incident_email(name):
    d = frappe.get_doc("Asset Incident", name)
    d.check_permission("email")
    if d.docstatus == 2 or not d.responsible_person:
        frappe.throw(_("Only active incidents with a responsible person can send an incident email."))
    recipient = frappe.db.get_value("Employee", d.responsible_person, "company_email")
    _email("Asset Incident Notice", recipient, d.doctype, d.name, d.as_dict())
