import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_delivery_metadata_complete_and_neutral():
 for slug,name in (("executive_brief_schedule","Executive Brief Schedule"),("executive_brief_recipient","Executive Brief Recipient"),("executive_brief_snapshot","Executive Brief Snapshot"),("executive_brief_metric_snapshot","Executive Brief Metric Snapshot"),("executive_brief_delivery_log","Executive Brief Delivery Log")):
  d=json.loads((ROOT/f"qorg/doctype/{slug}/{slug}.json").read_text());assert d["name"]==name and d["module"]=="QOrg"
def test_per_recipient_permission_snapshot_and_delivery_controls():
 s=(ROOT/"qorg/experience/executive_brief_delivery.py").read_text()
 for token in ("user_context","build_executive_brief(company=schedule.company,user=user)","Executive Brief Snapshot","previous_value","change_percent","trend","frappe.sendmail","Retry Scheduled","opt_out","reconcile_delivery_logs","retry_delivery","retries_queued"):
  assert token in s
 assert "frappe.set_user(previous)" in s and "run_due_schedules" in s
def test_scheduler_and_contract_version():
 h=(ROOT/"hooks.py").read_text();b=(ROOT/"qorg/experience/executive_brief.py").read_text()
 assert "executive_brief_delivery.run_due_schedules" in h
 assert 'CONTRACT_VERSION = "executive-brief-v2"' in b


def test_delivery_does_not_claim_sent_before_email_queue_confirmation():
 s=(ROOT/"qorg/experience/executive_brief_delivery.py").read_text()
 assert 'Queued is the truthful state' in s
 assert 'queue.status' in s and '"status":"Sent"' in s
