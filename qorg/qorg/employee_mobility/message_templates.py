import hashlib
WRAPPER="""{% set company_name = frappe.db.get_value('Company', doc.company, 'company_name') if doc.company else '' %}{% set logo = frappe.db.get_value('Company', doc.company, 'company_logo') if doc.company else '' %}{% set primary = frappe.db.get_value('Company', doc.company, 'custom_print_primary_color') if doc.company else '' %}{% set secondary = frappe.db.get_value('Company', doc.company, 'custom_print_accent_color') if doc.company else '' %}<div style=\"font-family:Arial,sans-serif;max-width:720px;margin:auto;border:1px solid #dfe3e8;border-radius:6px;overflow:hidden\"><div style=\"padding:18px 22px;background:{{ primary or '#137690' }};color:#fff\">{% if logo %}<img src=\"{{ logo }}\" alt=\"{{ company_name }}\" style=\"max-height:52px;max-width:180px;vertical-align:middle;background:#fff;padding:4px;border-radius:4px\">{% endif %}<strong style=\"margin-inline-start:12px\">{{ company_name }}</strong></div><div style=\"height:4px;background:{{ secondary or '#CBAE66' }}\"></div><div style=\"padding:22px;color:#1f2937\">__BODY__</div><div style=\"padding:12px 22px;background:#f5f7f9;color:#52606d;font-size:12px\">{{ _('This is an automated notification from the organization system.') }}<br><span dir=\"rtl\">هذا إشعار آلي من نظام المنظمة.</span></div></div>"""
TEMPLATES=(
 {"name":"Time Notice","subject":"Time Permission Update | تحديث إذن الوقت","body":"<p>{{ _('Time Permission') }}: <strong>{{ doc.name }}</strong></p><p>{{ _('Status') }}: {{ doc.permission_status }}</p><hr><div dir=\"rtl\"><p>إذن الوقت: <strong>{{ doc.name }}</strong></p><p>الحالة: {{ doc.permission_status }}</p></div>"},
 {"name":"Travel Notice","subject":"Travel Update | تحديث السفر","body":"<p>{{ _('Travel Request') }}: <strong>{{ doc.name }}</strong></p><p>{{ _('Status') }}: {{ doc.workflow_state }}</p><hr><div dir=\"rtl\"><p>طلب السفر: <strong>{{ doc.name }}</strong></p><p>الحالة: {{ doc.workflow_state }}</p></div>"},
 {"name":"Fleet Notice","subject":"Fleet Update | تحديث المركبات","body":"<p>{{ _(doc.doctype) }}: <strong>{{ doc.name }}</strong></p><p>{{ _('Action may be required.') }}</p><hr><div dir=\"rtl\"><p>{{ _(doc.doctype) }}: <strong>{{ doc.name }}</strong></p><p>قد يلزم اتخاذ إجراء.</p></div>"},)
NOTICE_TEMPLATE={"Time Approval":"Time Notice","Time Result":"Time Notice","Time Exception":"Time Notice","Time Action":"Time Notice","Travel Approval":"Travel Notice","Travel Ready":"Travel Notice","Report Due":"Travel Notice","Settlement Due":"Travel Notice","Fleet Approval":"Fleet Notice","Trip Overdue":"Fleet Notice","Unsafe Vehicle":"Fleet Notice","Low Rating":"Fleet Notice","Vehicle Assignment":"Fleet Notice","Feedback Request":"Fleet Notice"}
def _body(spec):return WRAPPER.replace("__BODY__",spec["body"])
def _signature(spec):return hashlib.sha256((spec["subject"]+"\n"+_body(spec)).encode()).hexdigest()

def _state_fields(frappe):
 if not frappe.db.exists("DocType","Managed Configuration State"):return None
 meta=frappe.get_meta("Managed Configuration State")
 fieldnames={x.fieldname for x in meta.fields}
 name_field=next((x for x in ("record_name","document_name","target_name") if x in fieldnames),None)
 hash_field=next((x for x in ("default_hash","content_hash","managed_hash") if x in fieldnames),None)
 version_field=next((x for x in ("managed_version","version") if x in fieldnames),None)
 return (name_field,hash_field,version_field) if name_field and hash_field else None
def _previous_hash(frappe,name):
 fields=_state_fields(frappe)
 if not fields:return None
 name_field,hash_field,_=fields
 return frappe.db.get_value("Managed Configuration State",{name_field:name},hash_field)
def _save_hash(frappe,name,value):
 fields=_state_fields(frappe)
 if not fields:return
 name_field,hash_field,version_field=fields;existing=frappe.db.exists("Managed Configuration State",{name_field:name});values={name_field:name,hash_field:value}
 if version_field:values[version_field]="employee-mobility-v2.0.8-review3"
 if existing:frappe.db.set_value("Managed Configuration State",existing,values,update_modified=False)
 else:
  values["doctype"]="Managed Configuration State";frappe.get_doc(values).insert(ignore_permissions=True)

def provision(frappe):
 if not frappe.db.exists("DocType","Email Template"):return [{"status":"skipped","reason":"Email Template is unavailable"}]
 meta=frappe.get_meta("Email Template");subject_field="subject" if meta.has_field("subject") else None;body_field=next((x for x in ("response","message","content") if meta.has_field(x)),None)
 if not subject_field or not body_field:return [{"status":"skipped","reason":"Email Template Meta has no supported subject/body fields"}]
 result=[]
 for spec in TEMPLATES:
  signature=_signature(spec);existing=frappe.db.exists("Email Template",spec["name"])
  if existing:
   doc=frappe.get_doc("Email Template",existing);current=hashlib.sha256(((doc.get(subject_field) or "")+"\n"+(doc.get(body_field) or "")).encode()).hexdigest();previous=_previous_hash(frappe,spec["name"])
   if current==signature:status="managed"
   elif previous and current==previous:
    doc.set(subject_field,spec["subject"]);doc.set(body_field,_body(spec));doc.save(ignore_permissions=True);status="updated-managed-default"
   else:status="preserved-user-customization"
   _save_hash(frappe,spec["name"],signature);result.append({"name":spec["name"],"status":status,"signature":signature});continue
  values={"doctype":"Email Template","name":spec["name"],subject_field:spec["subject"],body_field:_body(spec)}
  if meta.has_field("use_html"):values["use_html"]=1
  frappe.get_doc(values).insert(ignore_permissions=True);_save_hash(frappe,spec["name"],signature);result.append({"name":spec["name"],"status":"created","signature":signature})
 if frappe.get_meta("Notification").has_field("email_template"):
  for notice,template in NOTICE_TEMPLATE.items():
   if frappe.db.exists("Notification",notice):frappe.db.set_value("Notification",notice,{"email_template":template},update_modified=False)
 return result
