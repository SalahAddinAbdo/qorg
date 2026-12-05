import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def _doc(name):return json.loads((ROOT/f"doctype/{name}/{name}.json").read_text())
def test_accountability_is_grouped_without_field_loss():
 d=_doc("accountability_settings");o=d["field_order"]
 for n in ("service_levels_tab","roles_escalation_tab","portal_intake_tab","privacy_attachments_tab","retention_tab","diagnostics_tab"):assert n in o
 assert len(o)==len(set(o)); f={x["fieldname"]:x for x in d["fields"]};assert f["migration_section"].get("collapsible")==1
def test_task_management_is_grouped_and_runtime_outputs_are_read_only():
 d=_doc("task_management_settings");o=d["field_order"]
 for n in ("general_tab","assignment_tab","sla_escalation_tab","time_progress_tab","notifications_tab","summary_tab","summary_display_tab","migration_diagnostics_tab"):assert n in o
 f={x["fieldname"]:x for x in d["fields"]}
 for n in ("last_reconciliation_on","last_reconciliation_status","last_reconciliation_summary","summary_last_sent_on","summary_last_send_status","summary_last_send_summary"):assert f[n].get("read_only")==1
def test_workspace_links_to_accountability_and_task_settings():
 d=json.loads((ROOT/"workspace/organizational_settings/organizational_settings.json").read_text());links={x.get("link_to") for x in d["links"]}
 for n in ("Accountability Settings","Accountability Routing Rule","Task Management Settings"):assert n in links
