from pathlib import Path
import hashlib, json
import frappe
from qorg.qorg.signatures.provisioning import provision_signature_fields
DOCTYPE="Official Memorandum"; SIGNED="Official Memorandum"; MANUAL="Official Memorandum - Without Signatures"; CONFIG="Official Memorandum Signatures"
ROLES=("Memorandum First Signatory","Memorandum Second Signatory")
FORMATS={SIGNED:"official_memorandum.html",MANUAL:"official_memorandum_without_signatures.html"}
def provision_official_memorandum():
    _reconcile_legacy_language_values()
    for role in ROLES:
        if not frappe.db.exists("Role",role): frappe.get_doc({"doctype":"Role","role_name":role,"desk_access":1}).insert(ignore_permissions=True)
    for name,file_name in FORMATS.items(): _format(name,file_name)
    config=_signatures(); provision_signature_fields(config); _rules()

def _reconcile_legacy_language_values():
    """Normalize values from the former Select field to Frappe Language codes."""
    if not frappe.db.exists("DocType", DOCTYPE):
        return
    mapping = {"Arabic": "ar", "English": "en", "Bilingual": "en"}
    for old_value, language_code in mapping.items():
        names = frappe.get_all(DOCTYPE, filters={"language": old_value}, pluck="name")
        for name in names:
            frappe.db.set_value(
                DOCTYPE,
                name,
                "language",
                language_code,
                update_modified=False,
            )

def _hash(v): return hashlib.sha256((v or "").encode()).hexdigest()
def _hashes():
    p=Path(__file__).parent/"managed_template_hashes.json"; return json.loads(p.read_text()) if p.exists() else {}
def _managed_old(html):
    if not html: return False
    old=('frappe.form_dict.get("letterhead")',"doc.project or doc.department",'class="meta"','class="subject"')
    closing_before_data=('<p class="closing">' in html and "data-block" in html and html.find('<p class="closing">') < html.find("data-block"))
    return any(x in html for x in old) or ("memo-subject" in html and closing_before_data)
def _format(name,file_name):
    html=(Path(__file__).parent/"templates"/file_name).read_text(); defaults={"doc_type":DOCTYPE,"module":"QOrg","standard":"No","custom_format":1,"print_format_type":"Jinja","html":html,"disabled":0,"print_format_builder":0}
    if not frappe.db.exists("Print Format",name): frappe.get_doc({"doctype":"Print Format","name":name,**defaults}).insert(ignore_permissions=True); return
    doc=frappe.get_doc("Print Format",name)
    if doc.doc_type and doc.doc_type!=DOCTYPE: frappe.throw(f"Print Format {name} belongs to {doc.doc_type}")
    changed=False
    if doc.standard=="Yes" and doc.module=="QOrg": doc.standard="No"; changed=True
    for field in ("doc_type","module","print_format_type"):
        if not doc.get(field): doc.set(field,defaults[field]); changed=True
    if not doc.html or _hash(doc.html) in set(_hashes().get(name) or []) or _managed_old(doc.html):
        if doc.html!=html: doc.html=html; changed=True
    if changed: doc.save(ignore_permissions=True)
def _map(role,required):
    return {"signature_role":role,"auto_create_fields":1,"enabled":1,"hide_generated_fields":0,"signature_required":required,"allow_signature_replacement":1,"include_signature_notes":1,"allow_signature_date_edit_after_submit":0,"print_as_manual_signature":0,"hide_signature_from_print":0}
def _signatures():
    if not frappe.db.exists("Employee Signature Configuration",CONFIG):
        c=frappe.new_doc("Employee Signature Configuration"); c.configuration_name=CONFIG;c.document_type=DOCTYPE;c.print_format=SIGNED;c.priority=100;c.enabled=1
        c.append("signature_mappings",_map(ROLES[0],1));c.append("signature_mappings",_map(ROLES[1],0));c.insert(ignore_permissions=True);return c
    c=frappe.get_doc("Employee Signature Configuration",CONFIG); changed=False; existing={r.signature_role:r for r in c.signature_mappings if r.signature_role}
    for role,required in ((ROLES[0],1),(ROLES[1],0)):
        if role not in existing: c.append("signature_mappings",_map(role,required)); changed=True
    if changed:c.save(ignore_permissions=True)
    return c
def _rule(pf,sig): return {"enabled":1,"document_type":DOCTYPE,"target_print_format":pf,"page_number_mode":"Show","page_number_position":"Use Global","page_number_anchor":"Use Global","page_number_format":"Use Global","page_number_language":"Automatic","page_number_first_page":"Use Global","include_letter_head":1,"include_signatures":sig,"include_attachments":1}
def _rules():
    if not frappe.db.exists("DocType","Managed Print Format Rule") or not frappe.get_meta("Print Settings").has_field("qorg_rules"): return
    s=frappe.get_single("Print Settings"); rows=list(s.get("qorg_rules") or []); changed=False
    for pf,sig in ((SIGNED,1),(MANUAL,0)):
        if not any(r.document_type==DOCTYPE and r.target_print_format==pf for r in rows): s.append("qorg_rules",_rule(pf,sig)); changed=True
    if changed:s.save(ignore_permissions=True)
