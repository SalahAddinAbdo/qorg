#!/usr/bin/env bash
set -euo pipefail

SITE="${1:-}"
MODE="${2:---check}"

if [ -z "$SITE" ]; then
  echo "Usage: $0 <site> [--check|--apply]" >&2
  exit 2
fi

if [ "$MODE" != "--check" ] && [ "$MODE" != "--apply" ]; then
  echo "Mode must be --check or --apply" >&2
  exit 2
fi

run() {
  printf '+ '
  printf '%q ' "$@"
  printf '\n'
  if [ "$MODE" = "--apply" ]; then
    "$@"
  fi
}

echo "Enhanced Experience acceptance runner"
echo "Site: $SITE"
echo "Mode: $MODE"

run bench --site "$SITE" backup --with-files
run bench --site "$SITE" migrate
run bench build --app qorg
run bench --site "$SITE" clear-cache
run bench restart
run bench --site "$SITE" migrate
run bench --site "$SITE" execute qorg.run_experience_preflight.run
run bench --site "$SITE" run-tests --module qorg.qorg.experience.tests.test_registry_static
run bench --site "$SITE" run-tests --module qorg.qorg.document_cycles.tests.test_document_cycle_static
run bench --site "$SITE" run-tests --module qorg.qorg.design_system.test_design_system

echo
if [ "$MODE" = "--check" ]; then
  echo "Dry run complete. Re-run with --apply only on Staging after reviewing the commands."
else
  echo "Automated acceptance commands completed. Browser, permission, XSS, RTL/LTR, theme, and performance tests remain manual."
fi
