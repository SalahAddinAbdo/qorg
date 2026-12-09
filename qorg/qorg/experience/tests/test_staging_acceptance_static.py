from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_consolidated_acceptance_is_restricted_and_never_grants_production_acceptance():
 s=(ROOT/'qorg/experience/staging_acceptance.py').read_text()
 for name in ('preflight','metadata','final_audit','navigation','profile_preview','journeys'):
  assert f'"{name}"' in s
 assert 'frappe.only_for("System Manager")' in s
 assert '"production_accepted": False' in s
 assert '"STAGING_BLOCKED"' in s
 assert '.save(' not in s and 'db.set_value' not in s and '.insert(' not in s

def test_runner_is_dry_run_by_default_and_has_required_sequence():
 s=(ROOT/'run_experience_staging_acceptance.sh').read_text()
 assert 'MODE="${1:---check}"' in s
 for command in ('backup --with-files','migrate','build --app qorg','clear-cache','bench restart','staging_acceptance.run'):
  assert command in s
 assert 'Manual gates remain' in s


def test_runner_builds_valid_json_kwargs_without_shell_concatenation():
 s=(ROOT/'run_experience_staging_acceptance.sh').read_text()
 assert 'json.dumps({"company": company or None, "device_class": device})' in s
 assert '${COMPANY:+\\"$COMPANY\\"}${COMPANY:-null}' not in s
