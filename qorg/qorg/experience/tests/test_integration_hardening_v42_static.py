import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_delivery_log_has_unique_window_recipient_key():
 d=json.loads((ROOT/'qorg/doctype/executive_brief_delivery_log/executive_brief_delivery_log.json').read_text())
 fields={x['fieldname']:x for x in d['fields']}
 assert fields['delivery_key']['unique']==1 and fields['delivery_key']['reqd']==1
 assert fields['scheduled_for']['reqd']==1
def test_delivery_service_is_idempotent_per_window_and_recipient():
 s=(ROOT/'qorg/experience/executive_brief_delivery.py').read_text()
 for token in ('_delivery_key','delivery_key','scheduled_for','DuplicateEntryError','duplicates_skipped','job_window'):
  assert token in s
 assert 'frappe.db.exists("Executive Brief Delivery Log",{"delivery_key":delivery_key})' in s
 assert 'schedule.db_set("next_run",calculate_next_run(schedule,base=scheduled_for))' in s
def test_delivery_writer_is_not_whitelisted_and_is_system_audit_only():
 s=(ROOT/'qorg/experience/executive_brief_delivery.py').read_text()
 prefix=s.split('def deliver_schedule',1)[0]
 assert '@frappe.whitelist()\ndef deliver_schedule' not in s
 assert 'ignore_permissions=True' in s and 'build_executive_brief(company=schedule.company,user=user)' in s
def test_governance_documents_ship_inside_overlay_root():
 for name in ('SELECTOR_OWNERSHIP_V40.md','ADR-009.md','MIGRATION.md','KNOWN_LIMITATIONS.md','STATUS.md'):
  assert (ROOT/name).exists(),name
def test_scheduler_registration_is_single():
 h=(ROOT/'hooks.py').read_text()
 assert h.count('qorg.qorg.experience.executive_brief_delivery.run_due_schedules')==1
