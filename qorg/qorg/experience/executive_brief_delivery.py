"""Scheduled, per-recipient Executive Brief delivery with persisted snapshots."""
from __future__ import annotations
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from zoneinfo import ZoneInfo
import frappe
from frappe import _
from frappe.utils import add_to_date, cint, escape_html, get_datetime, now_datetime
from qorg.qorg.experience.executive_brief import build_executive_brief, CONTRACT_VERSION

@contextmanager
def user_context(user):
    previous=frappe.session.user
    try:
        frappe.set_user(user); yield
    finally: frappe.set_user(previous)

def calculate_next_run(schedule, base=None):
    zone=ZoneInfo(schedule.timezone or "UTC"); now=(base or datetime.now(timezone.utc)).astimezone(zone)
    raw=str(schedule.send_time or "08:00:00"); hour,minute,*rest=[int(x) for x in raw.split(":")]; candidate=now.replace(hour=hour,minute=minute,second=0,microsecond=0)
    if schedule.frequency=="Daily":
        if candidate<=now: candidate+=timedelta(days=1)
    elif schedule.frequency=="Weekly":
        target=["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"].index(schedule.day_of_week or "Monday")
        candidate+=timedelta(days=(target-candidate.weekday())%7)
        if candidate<=now: candidate+=timedelta(days=7)
    else:
        day=min(max(cint(schedule.day_of_month),1),28); candidate=candidate.replace(day=day)
        if candidate<=now:
            year=candidate.year+(candidate.month==12); month=1 if candidate.month==12 else candidate.month+1; candidate=candidate.replace(year=year,month=month,day=day)
    return candidate.astimezone(timezone.utc).replace(tzinfo=None)

def _recipient_users(schedule):
    users=[]
    for row in schedule.recipients:
        if not row.enabled or row.opt_out: continue
        if row.recipient_type=="User" and row.user: users.append((row.user,row.language or schedule.language))
        elif row.recipient_type=="Role" and row.role:
            names=frappe.get_all("Has Role",filters={"role":row.role,"parenttype":"User"},pluck="parent")
            users.extend((name,row.language or schedule.language) for name in names)
    result=[];seen=set()
    for user,language in users:
        if user in seen or user in {"Guest","Administrator"}: continue
        enabled,email=frappe.db.get_value("User",user,["enabled","email"]) or (0,None)
        if enabled and email: seen.add(user);result.append((user,email,language))
    return result

def _previous_metrics(schedule,user):
    name=frappe.db.get_value("Executive Brief Snapshot",{"schedule":schedule.name,"recipient_user":user},"name",order_by="generated_at desc")
    if not name:return {}
    doc=frappe.get_doc("Executive Brief Snapshot",name);return {r.metric_key:float(r.value or 0) for r in doc.metrics}

def _snapshot(schedule,user,payload):
    previous=_previous_metrics(schedule,user); rows=[]
    for metric in payload.get("metrics") or []:
        value=float(metric.get("value") or 0); old=previous.get(metric["key"]); change=None if old is None else value-old
        percent=None if old in {None,0} else change/abs(old)*100
        trend="Unavailable" if change is None else ("Up" if change>0 else "Down" if change<0 else "Flat")
        rows.append({"metric_key":metric["key"],"label":metric["label"],"value":value,"previous_value":old,"change_value":change,"change_percent":percent,"trend":trend,"definition":metric.get("definition"),"scope":metric.get("scope"),"filters_json":json.dumps(metric.get("filters") or {},sort_keys=True,default=str)})
        metric.update({"comparison":change,"trend":trend.lower(),"previous_value":old,"change_percent":percent})
    normalized=json.dumps({"company":schedule.company,"metrics":[r["metric_key"] for r in rows]},sort_keys=True)
    doc=frappe.get_doc({"doctype":"Executive Brief Snapshot","schedule":schedule.name,"recipient_user":user,"company":schedule.company,"generated_at":now_datetime(),"definition_version":CONTRACT_VERSION,"filter_hash":sha256(normalized.encode()).hexdigest(),"period_to":now_datetime(),"metrics":rows,"payload_json":json.dumps(payload,default=str)})
    doc.insert(ignore_permissions=True); return doc

def _render(schedule,user,payload):
    cards=[]
    for m in payload.get("metrics") or []:
        delta="" if m.get("comparison") is None else f" ({m['comparison']:+g}, {m.get('trend','')})"
        cards.append(f"<tr><td><strong>{escape_html(_(m['label']))}</strong><br><small>{escape_html(_(m.get('definition') or ''))}</small></td><td>{escape_html(m.get('display_value'))}{escape_html(delta)}</td></tr>")
    return f"<h2>{escape_html(_('Executive Brief'))}</h2><p>{escape_html(schedule.company)} · {escape_html(str(payload.get('generated_at') or ''))}</p><table>{''.join(cards)}</table><p><small>{escape_html(_('Generated under the recipient permissions.'))}</small></p>"

def _delivery_key(schedule_name,scheduled_for,user):
    normalized=get_datetime(scheduled_for).replace(microsecond=0).isoformat()
    return sha256(f"{schedule_name}|{normalized}|{user}".encode()).hexdigest()

def _log(schedule,user,email,correlation,scheduled_for,delivery_key,**values):
    data={"doctype":"Executive Brief Delivery Log","schedule":schedule.name,"recipient_user":user,"recipient_email":email,"company":schedule.company,"correlation_id":correlation,"scheduled_for":scheduled_for,"delivery_key":delivery_key,"permission_result":"Allowed"};data.update(values)
    doc=frappe.get_doc(data);doc.insert(ignore_permissions=True);return doc

def deliver_schedule(schedule_name,scheduled_for=None):
    """Deliver one immutable schedule window; the unique delivery key prevents duplicate recipient emails."""
    schedule=frappe.get_doc("Executive Brief Schedule",schedule_name)
    scheduled_for=get_datetime(scheduled_for or schedule.next_run or now_datetime()).replace(microsecond=0)
    correlation=frappe.generate_hash(length=16);errors=0;skipped=0
    for user,email,language in _recipient_users(schedule):
        delivery_key=_delivery_key(schedule.name,scheduled_for,user)
        if frappe.db.exists("Executive Brief Delivery Log",{"delivery_key":delivery_key}):
            skipped+=1;continue
        previous=frappe.session.user;log=None
        try:
            log=_log(schedule,user,email,correlation,scheduled_for,delivery_key,status="Queued",queued_at=now_datetime(),attempt_count=1,subject=(schedule.subject_template or "Executive Brief - {company}").format(company=schedule.company))
            with user_context(user): payload=build_executive_brief(company=schedule.company,user=user)
            if not payload.get("metrics"):
                log.db_set({"status":"Skipped","permission_result":"No Metrics","failure_reason":"No permitted metrics."});continue
            frappe.set_user(previous);snapshot=_snapshot(schedule,user,payload);message=_render(schedule,user,payload)
            log.db_set("snapshot",snapshot.name)
            frappe.sendmail(recipients=[email],subject=log.subject,message=message,reference_doctype="Executive Brief Delivery Log",reference_name=log.name,delayed=True)
            # Queued is the truthful state until Email Queue confirms delivery.
        except frappe.DuplicateEntryError:
            skipped+=1
        except Exception as exc:
            frappe.set_user(previous);errors+=1
            values={"status":"Retry Scheduled" if schedule.max_attempts>1 else "Failed","attempt_count":1,"next_retry_at":add_to_date(now_datetime(),minutes=cint(schedule.retry_minutes)),"failure_reason":f"{type(exc).__name__}: {exc}"[:1000]}
            if log: log.db_set(values)
            else:
                try:_log(schedule,user,email,correlation,scheduled_for,delivery_key,**values)
                except frappe.DuplicateEntryError:skipped+=1
        finally: frappe.set_user(previous)
    schedule.db_set({"last_run":now_datetime(),"last_status":"Completed with Errors" if errors else "Completed"})
    return {"schedule":schedule.name,"scheduled_for":scheduled_for,"errors":errors,"duplicates_skipped":skipped,"correlation_id":correlation}

def retry_delivery(log_name):
    log=frappe.get_doc("Executive Brief Delivery Log",log_name);schedule=frappe.get_doc("Executive Brief Schedule",log.schedule)
    attempt=cint(log.attempt_count)+1
    if attempt>cint(schedule.max_attempts):
        log.db_set({"status":"Failed","failure_reason":"Maximum delivery attempts exceeded."});return {"status":"Failed"}
    previous=frappe.session.user
    try:
        with user_context(log.recipient_user): payload=build_executive_brief(company=schedule.company,user=log.recipient_user)
        frappe.set_user(previous)
        if not payload.get("metrics"):
            log.db_set({"status":"Skipped","permission_result":"No Metrics","attempt_count":attempt});return {"status":"Skipped"}
        snapshot=_snapshot(schedule,log.recipient_user,payload);subject=(schedule.subject_template or "Executive Brief - {company}").format(company=schedule.company)
        frappe.sendmail(recipients=[log.recipient_email],subject=subject,message=_render(schedule,log.recipient_user,payload),reference_doctype="Executive Brief Delivery Log",reference_name=log.name,delayed=True)
        log.db_set({"status":"Queued","attempt_count":attempt,"queued_at":now_datetime(),"snapshot":snapshot.name,"failure_reason":None,"next_retry_at":None})
        return {"status":"Queued","attempt":attempt}
    except Exception as exc:
        frappe.set_user(previous);terminal=attempt>=cint(schedule.max_attempts)
        log.db_set({"status":"Failed" if terminal else "Retry Scheduled","attempt_count":attempt,"next_retry_at":None if terminal else add_to_date(now_datetime(),minutes=cint(schedule.retry_minutes)),"failure_reason":f"{type(exc).__name__}: {exc}"[:1000]})
        return {"status":"Failed" if terminal else "Retry Scheduled","attempt":attempt}
    finally: frappe.set_user(previous)

def reconcile_delivery_logs():
    """Reflect Email Queue outcomes without claiming delivery at enqueue time."""
    names=frappe.get_all("Executive Brief Delivery Log",filters={"status":"Queued"},pluck="name",limit_page_length=200)
    updated=0
    for name in names:
        queue=frappe.db.get_value("Email Queue",{"reference_doctype":"Executive Brief Delivery Log","reference_name":name},["name","status","modified"],as_dict=True)
        if not queue: continue
        status=str(queue.status or "").lower()
        if status=="sent": frappe.db.set_value("Executive Brief Delivery Log",name,{"status":"Sent","sent_at":queue.modified,"message_id":queue.name});updated+=1
        elif status in {"error","failed"}: frappe.db.set_value("Executive Brief Delivery Log",name,{"status":"Failed","failure_reason":"Email Queue reported delivery failure.","message_id":queue.name});updated+=1
    return updated

def run_due_schedules():
    now=now_datetime();names=frappe.get_all("Executive Brief Schedule",filters={"enabled":1,"next_run":["<=",now]},pluck="name")
    queued=0
    for name in names:
        schedule=frappe.get_doc("Executive Brief Schedule",name);scheduled_for=get_datetime(schedule.next_run).replace(microsecond=0)
        job_window=scheduled_for.isoformat().replace(":","-")
        frappe.enqueue("qorg.qorg.experience.executive_brief_delivery.deliver_schedule",schedule_name=name,scheduled_for=scheduled_for,queue="short",enqueue_after_commit=True,job_name=f"executive-brief:{name}:{job_window}")
        schedule.db_set("next_run",calculate_next_run(schedule,base=scheduled_for));queued+=1
    retry_names=frappe.get_all("Executive Brief Delivery Log",filters={"status":"Retry Scheduled","next_retry_at":["<=",now]},pluck="name",limit_page_length=100)
    for log_name in retry_names:frappe.enqueue("qorg.qorg.experience.executive_brief_delivery.retry_delivery",log_name=log_name,queue="short",enqueue_after_commit=True,job_name=f"executive-brief-retry:{log_name}")
    reconciled=reconcile_delivery_logs()
    return {"queued":queued,"retries_queued":len(retry_names),"reconciled":reconciled}

@frappe.whitelist()
def preview_schedule(name,user=None):
    frappe.only_for("System Manager");schedule=frappe.get_doc("Executive Brief Schedule",name);target=user or frappe.session.user
    with user_context(target): return build_executive_brief(company=schedule.company,user=target)
