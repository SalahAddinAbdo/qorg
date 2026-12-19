#!/usr/bin/env bash
set -euo pipefail

SITE="${SITE:-}"
MODE="${1:---check}"
COMPANY="${COMPANY:-}"
DEVICE_CLASS="${DEVICE_CLASS:-Desktop}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
REPORT_DIR="${REPORT_DIR:-logs/qorg-experience-acceptance-$STAMP}"

[ "$MODE" = "--check" ] || [ "$MODE" = "--apply" ] || { echo "Usage: $0 [--check|--apply]" >&2; exit 2; }
if [ "$MODE" = "--apply" ]; then
  [ -n "$SITE" ] || { echo "Set SITE explicitly for staging" >&2; exit 2; }
  [ "${QORG_STAGING_ACK:-}" = "STAGING_ONLY" ] || { echo "Set QORG_STAGING_ACK=STAGING_ONLY" >&2; exit 2; }
  [ "$SITE" != "erpq.erpq.net" ] || { echo "Refusing known production site" >&2; exit 2; }
fi
mkdir -p "$REPORT_DIR"

run() { printf '+ '; printf '%q ' "$@"; printf '\n'; if [ "$MODE" = "--apply" ]; then "$@"; fi; }

echo "Experience staging acceptance"
echo "Site: $SITE"
echo "Mode: $MODE"
echo "Reports: $REPORT_DIR"

run bench --site "$SITE" backup --with-files
run bench --site "$SITE" migrate
run bench build --app qorg
run bench --site "$SITE" clear-cache
run bench restart
run bench --site "$SITE" migrate

ARGS="$(python3 - "$COMPANY" "$DEVICE_CLASS" <<'PYJSON'
import json, sys
company, device = sys.argv[1], sys.argv[2]
print(json.dumps({"company": company or None, "device_class": device}))
PYJSON
)"
if [ "$MODE" = "--apply" ]; then
  bench --site "$SITE" execute qorg.qorg.experience.staging_acceptance.run --kwargs "$ARGS" | tee "$REPORT_DIR/staging_acceptance.json"
  bench --site "$SITE" run-tests --module qorg.qorg.experience.tests.test_registry_static | tee "$REPORT_DIR/registry_tests.log"
  bench --site "$SITE" run-tests --module qorg.qorg.experience.tests.test_metadata_quality_static | tee "$REPORT_DIR/metadata_tests.log"
  bench --site "$SITE" run-tests --module qorg.qorg.experience.tests.test_final_experience_audit | tee "$REPORT_DIR/final_audit_tests.log"
  printf '%s\n' "Manual gates remain: browser/console, RTL/LTR, roles/companies, journeys, print/PDF, accessibility and performance." | tee "$REPORT_DIR/MANUAL_GATES.txt"
else
  echo "Dry run complete. Nothing changed. Re-run with --apply on Staging only."
fi
