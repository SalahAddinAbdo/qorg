from __future__ import annotations

import json
from math import ceil
import frappe
from frappe import _
from frappe.utils import add_to_date, get_datetime, now_datetime


def _shift_settings(doc):
    if not doc.shift_type:
        return frappe._dict(determine_check_in_and_check_out="Strictly based on Log Type in Employee Checkin")
    return frappe.db.get_value("Shift Type", doc.shift_type,
        ["determine_check_in_and_check_out", "begin_check_in_before_shift_start_time", "allow_check_out_after_shift_end_time"], as_dict=True)


def _logs(doc):
    settings = _shift_settings(doc)
    before = int(settings.begin_check_in_before_shift_start_time if settings.begin_check_in_before_shift_start_time is not None else 120)
    after = int(settings.allow_check_out_after_shift_end_time if settings.allow_check_out_after_shift_end_time is not None else 120)
    start = add_to_date(doc.shift_start or doc.permitted_from, minutes=-before, as_datetime=True)
    end = add_to_date(doc.shift_end or doc.permitted_to, minutes=after, as_datetime=True)
    return frappe.get_all("Employee Checkin", filters={"employee": doc.employee, "time": ["between", [start, end]],
        "skip_auto_attendance": 0, "shift": doc.shift_type}, fields=["name", "time", "log_type", "shift", "attendance"], order_by="time asc, creation asc")


def _normalize(logs, method):
    normalized=[]
    explicit = method == "Strictly based on Log Type in Employee Checkin"
    for index,row in enumerate(logs):
        log_type=(row.log_type or "").upper() if explicit else ("IN" if index % 2 == 0 else "OUT")
        if log_type not in ("IN","OUT"):continue
        normalized.append(frappe._dict(name=row.name,time=get_datetime(row.time),log_type=log_type,shift=row.shift,attendance=row.attendance))
    return normalized, "Explicit Log Type" if explicit else "Alternating Logs"


def _pairs(logs):
    pairs=[]; pending=None; anomalies=[]
    for row in logs:
        if row.log_type=="IN":
            if pending is not None: anomalies.append(f"IN:{pending.name}:without-out")
            pending=row
        elif pending is None:
            anomalies.append(f"OUT:{row.name}:without-in")
        else:
            pairs.append((pending,row));pending=None
    if pending is not None: anomalies.append(f"IN:{pending.name}:without-out")
    return pairs,anomalies


def _round(minutes,step):
    step=max(1,int(step or 1));return int(ceil(max(0,minutes)/step)*step)


def _base(doc,logs,method,anomalies):
    return {"pairing_method":method,"first_in":logs[0].time if logs and logs[0].log_type=="IN" else None,
        "final_out":logs[-1].time if logs and logs[-1].log_type=="OUT" else None,
        "checkin_summary":json.dumps({"logs":[dict(x) for x in logs],"anomalies":anomalies},ensure_ascii=False,default=str),
        "reconciled_on":now_datetime(),"reconciled_by":frappe.session.user}


def compute(doc):
    raw=_logs(doc);settings=_shift_settings(doc);logs,method=_normalize(raw,settings.determine_check_in_and_check_out)
    pairs,anomalies=_pairs(logs);values=_base(doc,logs,method,anomalies)
    policy=json.loads(doc.policy_snapshot or "{}");grace=int(policy.get("grace_minutes") or 0);rounding=int(policy.get("rounding_minutes") or 1)
    approved=int(doc.approved_minutes if doc.approved_minutes is not None else doc.requested_minutes or 0)
    if doc.timing=="Full Shift":
        values.update(reconciliation_status="Not Required",actual_start=doc.shift_start,actual_end=doc.shift_end,
            actual_minutes=int((doc.shift_end-doc.shift_start).total_seconds()//60),excess_minutes=0,chargeable_minutes=0)
        return values
    if not logs:
        values.update(reconciliation_status="Missing Checkin",actual_minutes=0,excess_minutes=0,chargeable_minutes=0,pairing_method="Manual Review");return values
    if (method=="Explicit Log Type" and len(raw)!=len(logs)) or anomalies:
        values.update(reconciliation_status="Ambiguous",actual_minutes=0,excess_minutes=0,chargeable_minutes=0,pairing_method="Manual Review");return values
    start=end=None
    if doc.timing=="Temporary Exit":
        # Match exactly one OUT -> IN gap intersecting the approved window,
        # not the routine end-of-shift checkout or another permission.
        gaps=[(left[1].time,right[0].time) for left,right in zip(pairs,pairs[1:])
              if left[1].time<doc.permitted_to and right[0].time>doc.permitted_from]
        if len(gaps)==1:
            start,end=gaps[0]
            values.update(exit_out=start,return_in=end)
        elif not gaps and any(left.time<=doc.permitted_from and right.time>=doc.permitted_to for left,right in pairs):
            start=end=doc.permitted_from
        else:
            values.update(reconciliation_status="Ambiguous",actual_minutes=0,excess_minutes=0,chargeable_minutes=0,pairing_method="Manual Review");return values
    elif doc.timing=="Late Arrival":
        ins=[row for row in logs if row.log_type=="IN"]
        start=doc.shift_start;end=max(start,ins[0].time) if ins else None
    elif doc.timing=="Early Departure":
        outs=[row for row in logs if row.log_type=="OUT"]
        end=doc.shift_end;start=min(end,outs[-1].time) if outs else None
    else:
        values.update(reconciliation_status="Ambiguous",actual_minutes=0,excess_minutes=0,chargeable_minutes=0,pairing_method="Manual Review");return values
    if not start or not end:
        values.update(reconciliation_status="Missing Checkin",actual_start=start,actual_end=end,actual_minutes=0,excess_minutes=0,chargeable_minutes=0,pairing_method="Manual Review");return values
    if end<start:
        values.update(reconciliation_status="Ambiguous",actual_start=start,actual_end=end,actual_minutes=0,excess_minutes=0,chargeable_minutes=0,pairing_method="Manual Review");return values
    minutes=max(0,int((end-start).total_seconds()//60));chargeable=_round(max(0,minutes-grace),rounding);excess=max(0,chargeable-approved)
    status="Ambiguous" if anomalies and doc.timing=="Temporary Exit" else ("Exceeded" if excess else "Matched")
    values.update(reconciliation_status=status,actual_start=start,actual_end=end,actual_minutes=minutes,chargeable_minutes=chargeable,excess_minutes=excess)
    if status=="Ambiguous": values["pairing_method"]="Manual Review"
    return values
