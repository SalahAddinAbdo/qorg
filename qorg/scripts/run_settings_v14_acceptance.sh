#!/usr/bin/env bash
set -euo pipefail
if [ "$#" -ne 1 ]; then echo "Usage: $0 <site-name>" >&2; exit 2; fi
SITE="$1"
BENCH="${BENCH:-bench}"
OUT="${OUT:-settings_v14_acceptance_${SITE//[^A-Za-z0-9_.-]/_}.log}"
exec > >(tee "$OUT") 2>&1
echo "[1/8] Backup"
$BENCH --site "$SITE" backup --with-files
echo "[2/8] Migrate"
$BENCH --site "$SITE" migrate
echo "[3/8] Build"
$BENCH build --app qorg
echo "[4/8] Clear cache"
$BENCH --site "$SITE" clear-cache
echo "[5/8] Settings site tests"
$BENCH --site "$SITE" run-tests --app qorg --module qorg.qorg.enterprise_foundation.tests.settings.test_site
echo "[6/8] Foundation permission tests"
$BENCH --site "$SITE" run-tests --app qorg --module qorg.qorg.enterprise_foundation.tests.test_foundation_permissions
echo "[7/8] Runtime preflight and reconciliation"
$BENCH --site "$SITE" execute qorg.qorg.enterprise_foundation.runtime_preflight.run_settings_runtime_preflight
echo "[8/8] Scheduler status"
$BENCH --site "$SITE" doctor
echo "Acceptance automation completed. Complete the manual domain checklist before production approval."
