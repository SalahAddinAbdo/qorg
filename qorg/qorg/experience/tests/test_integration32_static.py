from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_staging_diagnostics_never_self_approve():
 s=(ROOT/'qorg/experience/staging_acceptance.py').read_text()
 assert '"staging_accepted": False' in s
 assert '"manual_gates_completed": False' in s
 assert 'DIAGNOSTICS_PASSED_MANUAL_GATES_PENDING' in s
 assert '"STAGING_ACCEPTED"' not in s
def test_apply_requires_explicit_staging_acknowledgement():
 s=(ROOT/'run_experience_staging_acceptance.sh').read_text()
 assert 'SITE="${SITE:-}"' in s
 assert 'QORG_STAGING_ACK' in s and 'STAGING_ONLY' in s
 assert '[ "$SITE" != "erpq.erpq.net" ]' in s
 assert 'MODE="${1:---check}"' in s
