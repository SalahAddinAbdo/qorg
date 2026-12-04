import frappe
from frappe.utils import flt,now_datetime,add_to_date

RANK={"Not Calculated":0,"Review Required":0,"Healthy":1,"Warning":2,"Critical":3,"Over Budget":4}

def settings():
    if not frappe.db.exists("DocType","Budget Control Settings"):return frappe._dict(warning_threshold=80,critical_threshold=95,include_open_commitments=1,enable_utilization_alerts=0)
    return frappe.get_single("Budget Control Settings")

def classify(budget,actual,commitment):
    cfg=settings();used=actual+(commitment if cfg.include_open_commitments else 0);utilization=(used/budget*100) if budget else 0
    if not budget:return utilization,"Review Required"
    if used>budget:return utilization,"Over Budget"
    if utilization>=flt(cfg.critical_threshold or 95):return utilization,"Critical"
    if utilization>=flt(cfg.warning_threshold or 80):return utilization,"Warning"
    return utilization,"Healthy"

def notify_transition(result,previous_status,trigger=None):
    cfg=settings();new=result["status"]
    if not cfg.enable_utilization_alerts or RANK.get(new,0)<2:return
    last=frappe.get_all("Budget Alert Log",filters={"budget_line":result["budget_line"],"budget_period":result["budget_period"]},fields=["sent_on","utilization","new_status"],order_by="sent_on desc",limit=1)
    repeat=False
    if last:
        cooldown=add_to_date(last[0].sent_on,hours=int(cfg.alert_cooldown_hours if cfg.alert_cooldown_hours is not None else 24))
        repeat=now_datetime()>=cooldown and flt(result["utilization"])-flt(last[0].utilization)>=flt(cfg.minimum_increase if cfg.minimum_increase is not None else 5)
    transitioned=RANK.get(new,0)>RANK.get(previous_status,0)
    if not transitioned and not repeat:return
    roles=[x.strip() for x in (cfg.recipient_roles or '').splitlines() if x.strip()]
    users=set()
    for role in roles:
        candidates=frappe.get_all("Has Role",filters={"role":role,"parenttype":"User"},pluck="parent",limit_page_length=0)
        users.update(user for user in candidates if frappe.db.get_value("User",user,"enabled"))
    users.update(x.strip() for x in (cfg.additional_recipients or '').replace(',', '\n').replace(';', '\n').splitlines() if x.strip() and frappe.db.get_value("User",x.strip(),"enabled"))
    doc=frappe.get_doc({"doctype":"Budget Alert Log","budget_line":result["budget_line"],"budget_period":result["budget_period"],"previous_status":previous_status,"new_status":new,"utilization":result["utilization"],"actual_amount":result["actual"],"commitment_amount":result["commitment"],"available_amount":result["available"],"trigger_voucher_type":getattr(trigger,"doctype",None),"trigger_voucher":getattr(trigger,"name",None),"sent_on":now_datetime(),"recipients":"\n".join(sorted(users)),"delivery_status":"Sent" if users else "Suppressed"}).insert(ignore_permissions=True)
    for user in users:
        if frappe.db.exists("User",user):frappe.get_doc({"doctype":"Notification Log","subject":f"Budget utilization {new}: {result['budget_line']}","email_content":f"Utilization is {result['utilization']:.2f}%. Available balance: {result['available']:.2f}.","for_user":user,"type":"Alert","document_type":"Budget Line","document_name":result["budget_line"]}).insert(ignore_permissions=True)
    frappe.db.set_value("Budget Line",result["budget_line"],{"last_alerted_status":new,"last_alerted_on":now_datetime(),"last_alerted_utilization":result["utilization"]},update_modified=False)
    return doc.name
