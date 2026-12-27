#!/usr/bin/env bash
set -euo pipefail
if [[ $# -ne 1 || -z "$1" ]]; then
  echo "Usage: $0 <dedicated-test-site>" >&2
  exit 2
fi
SITE="$1"
bench --site "$SITE" run-tests --module qorg.qorg.design_system.test_design_system
bench --site "$SITE" run-tests --module qorg.qorg.enterprise_foundation.tests.test_managed_configuration_state
bench --site "$SITE" run-tests --module qorg.qorg.enterprise_foundation.tests.test_writer_inventory
bench --site "$SITE" run-tests --module qorg.qorg.enterprise_foundation.tests.test_legacy_integrity
bench --site "$SITE" run-tests --module qorg.qorg.enterprise_foundation.tests.test_foundation_permissions
bench --site "$SITE" run-tests --module qorg.qorg.enterprise_foundation.tests.test_workflow_responsibility
