import frappe
DOCTYPES=("Employee Time Permission","Travel Request","Travel Report","Vehicle Request","Vehicle Trip","Vehicle Inspection")
def provision():
 result=[]
 universal=frappe.db.exists("Print Format","Q Universal")
 if not universal:return [{"status":"skipped","reason":"Q Universal print format is not installed"}]
 for doctype in DOCTYPES:
  if not frappe.db.exists("DocType",doctype):continue
  name=f"{doctype}-main-print"
  existing=frappe.db.exists("Property Setter",name)
  if existing:result.append({"doctype":doctype,"status":"preserved"});continue
  doc=frappe.get_doc({"doctype":"Property Setter","name":name,"doc_type":doctype,"doctype_or_field":"DocType","property":"default_print_format","value":"Q Universal","property_type":"Data","module":"QOrg","is_system_generated":1})
  doc.insert(ignore_permissions=True);result.append({"doctype":doctype,"status":"created"})
 return result
