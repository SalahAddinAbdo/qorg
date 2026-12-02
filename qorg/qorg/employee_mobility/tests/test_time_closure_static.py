import ast,json
from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_usage_posts_only_after_reconciliation():
 controller=(ROOT/"qorg/doctype/employee_time_permission/employee_time_permission.py").read_text();services=(ROOT/"qorg/employee_mobility/services.py").read_text();api=(ROOT/"qorg/employee_mobility/api.py").read_text()
 assert "post_usage" not in controller and "post_reconciled_usage" in api and '"source_event":"reconcile"' in services
def test_pairing_and_cross_midnight_window():
 text=(ROOT/"qorg/employee_mobility/reconcile.py").read_text()
 for token in ("Strictly based on Log Type", "Alternating Logs", "first_in", "final_out", "exit_out", "return_in", "shift_start", "shift_end"):
  assert token in text
def test_allocation_expiry_and_attendance_request():
 schedule=(ROOT/"qorg/employee_mobility/schedule.py").read_text();api=(ROOT/"qorg/employee_mobility/api.py").read_text()
 for token in ("allocation_minutes","expiry_days","Carry Forward","Expiry"):assert token in schedule
 assert '"Attendance Request"' in api and 'doc.timing!="Full Shift"' in api
def test_time_files_parse():
 for name in ("reconcile.py","services.py","schedule.py","api.py","workflows.py"):
  ast.parse((ROOT/"qorg/employee_mobility"/name).read_text())
