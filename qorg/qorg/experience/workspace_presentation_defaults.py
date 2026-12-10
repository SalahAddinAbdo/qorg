import frappe
DEFAULTS={
'Management Overview':('Management Overview','Executive visibility across the organization','dashboard'),
'Projects and Results':('Projects and Results','Projects, activities and results','project'),
'Finance and Funding':('Finance and Funding','Budgets, grants and financial control','accounting'),
'People and Workforce':('People and Workforce','People, recruitment and workforce operations','users'),
'Documents and Governance':('Documents and Governance','Documents, compliance and governance','file'),
'Inventory and Assets':('Inventory and Assets','Stock, assets and custody','stock'),
'Procurement and Contracts':('Procurement and Contracts','Purchasing, suppliers and contracts','shopping-cart'),
'Travel and Fleet Operations':('Travel and Fleet Operations','Travel, vehicles and fleet services','car'),
'Administration and Setup':('Administration and Setup','System administration and setup','settings'),
'Buying':('Buying','Suppliers, orders and bills','shopping-bag'),'Stock':('Stock','Items, warehouses and movements','stock'),'Assets':('Assets','Equipment and maintenance','asset'),
}
def provision_workspace_presentations():
 if not frappe.db.exists('DocType','Workspace Presentation'):return
 for workspace,(title,subtitle,icon) in DEFAULTS.items():
  if not frappe.db.exists('Workspace',workspace) or frappe.db.exists('Workspace Presentation',workspace):continue
  frappe.get_doc({'doctype':'Workspace Presentation','workspace':workspace,'enabled':1,'use_theme_colors':1,'title':title,'subtitle':subtitle,'icon':icon,'header_style':'Gradient','metric_columns':4}).insert(ignore_permissions=True)
