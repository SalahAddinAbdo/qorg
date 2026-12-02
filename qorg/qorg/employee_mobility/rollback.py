import frappe
MANAGED_WORKFLOWS=("Time Permission","Travel Request Flow","Travel Report Flow","Vehicle Request Flow","Vehicle Trip Flow")
MANAGED_NOTIFICATIONS=("Time Approval","Time Result","Time Exception","Time Action","Travel Approval","Travel Ready","Report Due","Settlement Due","Fleet Approval","Trip Overdue","Unsafe Vehicle","Low Rating")

def disable_configuration():
    changed={"workflows":[],"notifications":[]}
    for name in MANAGED_WORKFLOWS:
        if frappe.db.exists("Workflow",name):frappe.db.set_value("Workflow",name,"is_active",0);changed["workflows"].append(name)
    for name in MANAGED_NOTIFICATIONS:
        if frappe.db.exists("Notification",name):frappe.db.set_value("Notification",name,"enabled",0);changed["notifications"].append(name)
    frappe.clear_cache();return changed
