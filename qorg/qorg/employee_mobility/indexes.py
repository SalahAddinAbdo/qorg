import frappe
INDEXES={"Employee Time Permission":{"qorg_time_employee_date":["employee","permission_date","workflow_state"]},"Travel Request":{"qorg_travel_employee_state":["employee","workflow_state","qorg_departure"]},"Travel Report":{"qorg_report_state_due":["workflow_state","report_due","company"]},"Vehicle Request":{"qorg_vehicle_window":["vehicle","required_from","required_until","docstatus"],"qorg_driver_window":["driver","required_from","required_until","docstatus"]},"Vehicle Trip":{"qorg_trip_window":["vehicle","planned_departure","planned_return","docstatus"]}}
def provision():
 result=[]
 for doctype,indexes in INDEXES.items():
  if not frappe.db.exists("DocType",doctype):continue
  table=f"tab{doctype}";columns={row.Field for row in frappe.db.sql(f"show columns from `{table}`",as_dict=True)};existing={row.Key_name for row in frappe.db.sql(f"show index from `{table}`",as_dict=True)}
  for name,fields in indexes.items():
   if any(field not in columns for field in fields):result.append({"index":name,"status":"skipped-missing-column"});continue
   if name in existing:result.append({"index":name,"status":"preserved"});continue
   columns_sql=", ".join(f"`{field}`" for field in fields);frappe.db.sql(f"alter table `{table}` add index `{name}` ({columns_sql})");result.append({"index":name,"status":"created"})
 return result
def snapshot():
 rows=[]
 for doctype,indexes in INDEXES.items():
  if not frappe.db.exists("DocType",doctype):continue
  existing={row.Key_name for row in frappe.db.sql(f"show index from `tab{doctype}`",as_dict=True)}
  rows.extend(f"{doctype}:{name}" for name in indexes if name in existing)
 return sorted(rows)
