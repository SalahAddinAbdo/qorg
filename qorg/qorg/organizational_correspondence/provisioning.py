from __future__ import annotations
import hashlib,json
from pathlib import Path
import frappe
from frappe import _
from qorg.qorg.signatures.provisioning import provision_signature_fields
DOCTYPE="Official Memorandum";SIGNED="Official Memorandum";MANUAL="Official Memorandum - Without Signatures";CONFIGURATION="Official Memorandum Signatures";ROLES=("Memorandum First Signatory","Memorandum Second Signatory")
PRINT_FORMATS={SIGNED:"official_memorandum.html",MANUAL:"official_memorandum_without_signatures.html"}
MAPPING_DEFAULTS={ROLES[0]:{"signature_required":1,"signature_role_description":"Primary Official Memorandum Signatory"},ROLES[1]:{"signature_required":0,"signature_role_description":"Secondary Official Memorandum Signatory"}}
def provision_official_memorandum():
 _roles()
 for name,template in PRINT_FORMATS.items():_format(name,template)
 config=_signatures();provision_signature_fields(config);_numbering_rules()
def _roles():
 for role in ROLES:
  if not frappe.db.exists("Role",role):frappe.get_doc({"doctype":"Role","role_name":role,"desk_access":1}).insert(ignore_permissions=True)
def _hash(v):return hashlib.sha256((v or "").encode("utf-8")).hexdigest()
def _hashes():
 p=Path(__file__).parent/"managed_template_hashes.json";return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
def _legacy_default(html):
    if not html:
        return False

    old_layout_markers = (
        "doc.project or doc.department",
        'class="meta"',
        'class="subject"',
    )

    return any(
        marker in html
        for marker in old_layout_markers
    )

def _format(name,template):
 html=(Path(__file__).parent/"templates"/template).read_text(encoding="utf-8");defaults={"doc_type":DOCTYPE,"module":"QOrg","standard":"No","custom_format":1,"print_format_type":"Jinja","html":html,"disabled":0,"print_format_builder":0}
 if not frappe.db.exists("Print Format",name):frappe.get_doc({"doctype":"Print Format","name":name,**defaults}).insert(ignore_permissions=True);return
 doc=frappe.get_doc("Print Format",name)
 if doc.doc_type and doc.doc_type!=DOCTYPE:frappe.throw(_("Print Format {0} belongs to {1}; expected {2}.").format(name,doc.doc_type,DOCTYPE))
 changed=False
 if doc.standard=="Yes" and doc.module=="QOrg" and name in PRINT_FORMATS:
  doc.standard="No";changed=True
 for field in ("doc_type","module","print_format_type"):
  if doc.get(field) in (None,""):doc.set(field,defaults[field]);changed=True
 current=_hash(doc.html);managed=set(_hashes().get(name) or [])
 if not doc.html or current in managed or _legacy_default(doc.html):doc.html=html;changed=True
 if changed:doc.save(ignore_permissions=True)
def _mapping(role):
 d=MAPPING_DEFAULTS[role];return {"signature_role":role,"signature_role_description":d["signature_role_description"],"auto_create_fields":1,"enabled":1,"hide_generated_fields":0,"signature_required":d["signature_required"],"allow_signature_replacement":1,"include_signature_notes":1,"allow_signature_date_edit_after_submit":0,"print_as_manual_signature":0,"hide_signature_from_print":0}
def _signatures():
 if not frappe.db.exists("Employee Signature Configuration",CONFIGURATION):
  c=frappe.new_doc("Employee Signature Configuration");c.configuration_name=CONFIGURATION;c.document_type=DOCTYPE;c.print_format=SIGNED;c.priority=100;c.enabled=1;c.print_all_signatures_as_manual=0
  for role in ROLES:c.append("signature_mappings",_mapping(role))
  c.insert(ignore_permissions=True);return c
 c=frappe.get_doc("Employee Signature Configuration",CONFIGURATION);changed=False
 if c.document_type and c.document_type!=DOCTYPE:frappe.throw(_("Signature Configuration belongs to another DocType."))
 for field,default in (("configuration_name",CONFIGURATION),("document_type",DOCTYPE),("print_format",SIGNED)):
  if c.get(field) in (None,""):c.set(field,default);changed=True
 existing={r.signature_role:r for r in c.signature_mappings if r.signature_role}
 for role in ROLES:
  row=existing.get(role)
  if row is None:c.append("signature_mappings",_mapping(role));changed=True;continue
  for field,default in _mapping(role).items():
   if field!="signature_role" and row.get(field) in (None,""):row.set(field,default);changed=True
 if changed:c.save(ignore_permissions=True)
 return c
def _rule_values(pf,signatures):return {"enabled":1,"document_type":DOCTYPE,"target_print_format":pf,"page_number_mode":"Show","page_number_position":"Use Global","page_number_anchor":"Use Global","page_number_format":"Use Global","page_number_language":"Automatic","page_number_first_page":"Use Global","include_letter_head":1,"include_signatures":signatures,"include_attachments":1}
def _old_managed_rule(row,signatures):
 return row.page_number_mode=="Use Global" and row.page_number_position=="Use Global" and row.page_number_anchor=="Use Global" and row.page_number_format=="Use Global" and row.page_number_language=="Automatic" and row.page_number_first_page=="Use Global" and int(row.include_letter_head or 0)==1 and int(row.include_signatures or 0)==signatures
def _numbering_rules():
 if not frappe.db.exists("DocType","Managed Print Format Rule") or not frappe.get_meta("Print Settings").has_field("qorg_rules"):return
 settings=frappe.get_single("Print Settings");rows=list(settings.get("qorg_rules") or []);changed=False
 for pf,signatures in ((SIGNED,1),(MANUAL,0)):
  matches=[r for r in rows if r.document_type==DOCTYPE and r.target_print_format==pf]
  if not matches:settings.append("qorg_rules",_rule_values(pf,signatures));changed=True;continue
  row=matches[0]
  if _old_managed_rule(row,signatures):row.page_number_mode="Show";changed=True
  for field,default in _rule_values(pf,signatures).items():
   if field not in ("document_type","target_print_format") and row.get(field) in (None,""):row.set(field,default);changed=True
 if changed:settings.save(ignore_permissions=True)
