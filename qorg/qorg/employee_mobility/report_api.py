import frappe
from frappe import _

@frappe.whitelist()
def make_tasks(name):
    report=frappe.get_doc("Travel Report",name);report.check_permission("write")
    if report.docstatus!=1:frappe.throw(_("Submit the Travel Report first."))
    created=[]
    for row in report.results or []:
        if not row.next_action or row.task:continue
        task=frappe.get_doc({"doctype":"Task","subject":row.next_action,"project":report.project,
            "exp_end_date":row.due_date,"description":row.remarks or row.pending_work})
        task.insert()
        if row.owner_user:frappe.share.add("Task",task.name,row.owner_user,read=1,write=1,share=0)
        frappe.db.set_value(row.doctype,row.name,"task",task.name);created.append(task.name)
    return created
