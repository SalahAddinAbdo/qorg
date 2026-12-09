# Selector ownership v4.0

| Source | Final responsibility | Consolidation decision |
|---|---|---|
| `qorg_ui_tokens.css/js` | Legacy-compatible token publication | Keep; consumed by v2 tokens and runtime |
| `qorg_design_system_v2.css` | Tokens, primitives and general layout foundations | Keep as canonical design-system foundation |
| `experience_components_v2.css` | Desk component adapters, controls, dialogs, tables and state surfaces | Canonical component owner; absorbed `qorg_component_theme_adapter.css` |
| `qorg_theme_runtime.css/js` | Legacy shell compatibility, theme scope and route/runtime attributes | Keep temporarily; no longer owns Native Select patch file separately |
| `qorg_login_experience.bundle.scss/js` | Authentication rendering and compatibility behavior | Canonical login owner; absorbed both login hotfix files |
| Surface CSS (`document_experience`, `journey_experience`, `mobile_experience`, `web_experience_v2`) | Surface-specific presentation only | Keep; must not own global component selectors |

## Retired source files
- `qorg_login_experience_hotfix.css`
- `qorg_login_experience_hotfix.js`
- `qorg_native_select_v134.css` (its rules were already merged into `qorg_theme_runtime.css`)
- `qorg_component_theme_adapter.css`

The included `qorg/source_cleanup_v40.sh` removes these exact obsolete files after the cumulative overlay. No framework, ERPNext or HRMS file is touched.
