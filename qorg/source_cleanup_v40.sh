#!/usr/bin/env bash
set -euo pipefail
APP_ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}"
for relative in \
  public/css/qorg_login_experience_hotfix.css \
  public/js/qorg_login_experience_hotfix.js \
  public/css/qorg_native_select_v134.css \
  public/css/qorg_component_theme_adapter.css
do
  target="$APP_ROOT/$relative"
  if [ -f "$target" ]; then rm -f "$target"; echo "Removed $relative"; fi
done
