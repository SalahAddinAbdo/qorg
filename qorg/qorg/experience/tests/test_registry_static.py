import json
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[4]


def _registry_module():
    path = ROOT / "qorg/qorg/experience/registry.py"
    return path, ast.parse(path.read_text())


def test_registry_is_pure_and_does_not_import_frappe():
    path, tree = _registry_module()
    imports = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert "import frappe" not in path.read_text()
    assert not any(isinstance(node, ast.ImportFrom) and node.module == "frappe" for node in imports)


def test_registry_declares_core_experience_features_and_safe_fallbacks():
    from qorg.qorg.experience.registry import FEATURE_REGISTRY, validate_registry
    assert not validate_registry()
    for key in (
        "design_system", "budget_control", "payroll_allocation", "service_allowance",
        "shared_cost_allocation", "extended_procurement", "procurement_controls",
        "public_accountability_intake", "public_accountability_tracking",
    ):
        assert key in FEATURE_REGISTRY
        assert FEATURE_REGISTRY[key]["fallback"] in {"Standard Only", "Hide"}


def test_experience_service_reuses_existing_feature_engines():
    source = (ROOT / "qorg/qorg/experience/service.py").read_text()
    assert "resolve_feature_state" in source
    assert "get_company_effective_setting" in source
    assert "frappe.has_permission" in source
    assert "configured_enabled" in source


def test_presets_use_existing_qorg_workspace_names():
    from qorg.qorg.experience.presets import get_presets
    workspace_names = {
        "Administration and Setup", "Documents and Governance", "Finance and Funding",
        "Inventory and Assets", "Management Overview", "People and Workforce",
        "Procurement and Contracts", "Projects and Results", "Travel and Fleet Operations",
    }
    for modules in get_presets().values():
        assert modules
        assert all(row["workspace"] in workspace_names for row in modules)


def test_profile_resolution_priority_is_explicit_and_safe():
    source = (ROOT / "qorg/qorg/experience/profile_service.py").read_text()
    for score in ("400", "300", "200", "100"):
        assert f"specificity = {score}" in source
    assert "frappe.has_permission(\"Workspace\"" in source
    assert "resolve_experience_feature" in source
    assert '"enabled": bool(settings and cint(settings.enabled))' in source


def test_smart_home_is_page_scoped_and_keeps_standard_fallback():
    css = (ROOT / "qorg/public/css/qorg_smart_home.css").read_text()
    js = (ROOT / "qorg/qorg/page/qorg_home/qorg_home.js").read_text()
    hooks = (ROOT / "qorg/hooks.py").read_text()
    assert '.page-container[data-page-route="qorg-home"]' in css
    assert "qorg-smart-home" in css
    assert "prefers-reduced-motion" in css
    assert "get_effective_experience" in js
    assert "Open Management Overview" in js
    assert "qorg_smart_home.css" in hooks
    assert "qorg-home" not in hooks.split("app_home", 1)[1].split("\n", 1)[0]


def test_smart_home_escapes_server_labels_and_uses_workspace_routing():
    source = (ROOT / "qorg/qorg/page/qorg_home/qorg_home.js").read_text()
    assert "frappe.utils.escape_html(module.label" in source
    assert 'frappe.set_route("workspace"' in source
    assert "aria-live" in source
    assert "request_id" in source


def test_smart_home_v2_reuses_permission_aware_design_system_menus():
    source = (ROOT / "qorg/qorg/experience/home_service.py").read_text()
    assert "get_quick_create_menu" in source
    assert "get_open_menu" in source
    assert 'frappe.get_list(\n        "Company"' in source
    providers = (ROOT / "qorg/qorg/experience/attention_providers.py").read_text()
    assert 'filters={"allocated_to": context["user"], "status": "Open"}' in providers
    assert 'frappe.has_permission(row.reference_type, "read"' in providers
    assert "frappe.get_all" not in source


def test_smart_home_v2_sections_are_configurable_and_safe():
    service = (ROOT / "qorg/qorg/experience/profile_service.py").read_text()
    page = (ROOT / "qorg/qorg/page/qorg_home/qorg_home.js").read_text()
    for key in ("company_selector", "quick_actions", "open_items", "attention"):
        assert key in service
    assert "render_company_selector" in page
    assert "render_v2_sections" in page
    assert "frappe.new_doc" in page
    assert "frappe.datetime.str_to_user" in page
    assert "frappe.set_route(...item.route)" in page


def test_attention_framework_is_typed_bounded_and_permission_aware():
    framework = (ROOT / "qorg/qorg/experience/attention.py").read_text()
    providers = (ROOT / "qorg/qorg/experience/attention_providers.py").read_text()
    assert "ProviderDefinition" in framework
    assert "Duplicate attention provider" in framework
    assert 'candidate_limit(context["limit"])' in providers
    assert 'filters={"allocated_to": context["user"], "status": "Open"}' in providers
    assert 'frappe.has_permission(row.reference_doctype, "read"' in providers
    assert 'frappe.get_all' not in providers
    assert 'frappe.log_error' in framework


def test_attention_framework_has_safe_severity_contract_and_diagnostics():
    source = (ROOT / "qorg/qorg/experience/attention.py").read_text()
    assert '{"critical", "overdue", "pending", "info"}' in source
    assert '"diagnostics": diagnostics' in source
    assert 'items[: max(0, int(limit or 0))]' in source


def test_business_attention_providers_use_canonical_statuses_and_feature_gate():
    providers = (ROOT / "qorg/qorg/experience/attention_providers.py").read_text()
    framework = (ROOT / "qorg/qorg/experience/attention.py").read_text()
    for key in ("budget_alerts", "project_deliverables", "project_activities", "evaluation_assignments"):
        assert f'key="{key}"' in providers
    assert 'feature_key="budget_control"' in providers
    assert 'resolve_experience_feature' in framework
    assert '"reviewer_user": context["user"]' in providers
    assert '"Completed", "Cancelled", "Inactive"' in providers
    assert '"Approved", "Waived", "Rejected", "Cancelled"' in providers
    assert "frappe.get_all" not in providers


def test_attention_profile_configuration_deduplicates_and_limits_providers():
    framework = (ROOT / "qorg/qorg/experience/attention.py").read_text()
    profile = (ROOT / "qorg/qorg/experience/profile_service.py").read_text()
    assert 'provider_config: list[dict] | list[str]' in framework
    assert 'provider_limit = max(1, min' in framework
    assert 'deduped = {}' in framework
    assert 'identity = tuple(route)' in framework
    assert 'provider_counts' in framework
    assert '"attention_providers": providers' in profile


def test_role_snapshot_reuses_attention_payload_without_new_queries():
    source = (ROOT / "qorg/qorg/experience/snapshot.py").read_text()
    home = (ROOT / "qorg/qorg/experience/home_service.py").read_text()
    assert "MODULE_PROVIDERS" in source
    assert "build_module_counters" in source
    assert "build_role_snapshot" in source
    assert "frappe" not in source
    assert '"module_counters": build_module_counters' in home
    assert '"role_snapshot": build_role_snapshot' in home


def test_journey_projection_reuses_existing_document_cycle_engine():
    source = (ROOT / "qorg/qorg/experience/journeys.py").read_text()
    assert "get_project_document_cycles" in source
    assert "CYCLE_REGISTRY" in source
    assert "resolve_experience_feature" in source
    assert "STANDARD_PROCUREMENT_STAGES" in source
    assert '"Standard Only"' in source
    assert '"Hidden"' in source
    assert 'projected["nodes"]' in source
    assert 'projected["edges"]' in source
    assert "frappe.get_all" not in source


def test_procurement_standard_fallback_keeps_erpnext_backbone_only():
    import ast
    source = (ROOT / "qorg/qorg/experience/journeys.py").read_text()
    tree = ast.parse(source)
    assignment = next(node for node in tree.body if isinstance(node, ast.Assign) and any(getattr(target, "id", None) == "STANDARD_PROCUREMENT_STAGES" for target in node.targets))
    stages = ast.literal_eval(assignment.value)
    assert stages == (
        "request", "solicitation", "submission", "order_contract",
        "receipt_acceptance", "invoice", "payment",
    )
    for extended in ("process", "opening", "evaluation", "award", "closure"):
        assert extended not in stages

def test_journey_ui_uses_feature_aware_projection_and_responsive_rail():
    api=(ROOT/'qorg/qorg/project_management/ui_api.py').read_text(); vue=(ROOT/'islands/src/document_cycles/Root.vue').read_text(); css=(ROOT/'islands/src/shared/theme.css').read_text()
    assert 'get_project_journey(project, cycle)' in api
    assert 'qorg-journey-rail' in vue and 'meta.mode' in vue and 'journeyStages' in vue
    assert 'overflow-x:auto' in css and 'scroll-snap-type' in css

def test_journey_ui_v2_uses_server_stage_summary_and_state_contract():
    journey=(ROOT/'qorg/qorg/experience/journeys.py').read_text(); api=(ROOT/'qorg/qorg/project_management/ui_api.py').read_text(); vue=(ROOT/'islands/src/document_cycles/Root.vue').read_text(); css=(ROOT/'islands/src/shared/theme.css').read_text()
    assert '_stage_summary' in journey and '_stage_state' in journey
    assert '"kind": "standard" if stage in standard else "extended"' in journey
    assert '"stage_summary": graph.get("stage_summary")' in api
    assert 'journeyStages' in vue and 'stageCounts' not in vue
    for state in ('completed','active','overdue','blocked','empty'):
        assert f'is-{state}' in css
    assert 'aria-pressed' in vue and 'stageAria' in vue

def test_security_hardening_protects_admin_apis_routes_and_diagnostics():
    api=(ROOT/'qorg/qorg/experience/api.py').read_text(); home=(ROOT/'qorg/qorg/experience/home_service.py').read_text(); page=(ROOT/'qorg/qorg/page/qorg_home/qorg_home.js').read_text(); ui=(ROOT/'qorg/qorg/project_management/ui_api.py').read_text()
    assert api.count('_require_system_manager()') >= 3
    assert 'window.location.assign' not in page
    assert 'diagnostics_enabled' in home and '"System Manager" in frappe.get_roles' in home
    assert 'token = str(query).strip().lower()[:200]' in ui
    assert 'if cycle not in JOURNEY_REGISTRY' in ui


def test_config_version_and_invalidation_are_wired_to_settings_and_profiles():
    cache=(ROOT/'qorg/qorg/experience/cache.py').read_text(); settings=(ROOT/'qorg/qorg/doctype/experience_settings/experience_settings.py').read_text(); profile=(ROOT/'qorg/qorg/doctype/experience_profile/experience_profile.py').read_text(); service=(ROOT/'qorg/qorg/experience/profile_service.py').read_text()
    assert 'qorg:experience:config_version' in cache
    assert 'clear_experience_cache(' in settings
    assert profile.count('clear_experience_cache(') >= 2
    assert '"config_version": get_config_version()' in service


def test_journey_projection_reconnects_visible_nodes_through_hidden_stages():
    source=(ROOT/'qorg/qorg/experience/journeys.py').read_text()
    assert 'adjacency = {}' in source
    assert 'queue.extend(adjacency.get(target, ()))' in source
    assert 'projected_edges.add((source, target))' in source


def test_experience_child_doctypes_have_controllers_and_clean_grid_metadata():
    import json
    child_root = ROOT / "qorg/qorg/doctype"
    for path in child_root.glob("experience_profile_*/*.json"):
        data = json.loads(path.read_text())
        if not data.get("istable"):
            continue
        assert path.with_suffix(".py").exists(), data["name"]
        assert data.get("permissions") == []
        assert data.get("editable_grid") == 1
        assert all(int(row.get("columns") or 0) <= 8 for row in data.get("fields") or [])


def test_experience_forms_use_clear_columns_and_full_width_child_tables():
    import json
    for slug in ("experience_settings", "experience_profile"):
        path = ROOT / f"qorg/qorg/doctype/{slug}/{slug}.json"
        data = json.loads(path.read_text())
        fields = {row["fieldname"]: row for row in data["fields"]}
        assert data["field_order"] == [row["fieldname"] for row in data["fields"]]
        for index, fieldname in enumerate(data["field_order"]):
            row = fields[fieldname]
            if row["fieldtype"] == "Table":
                assert index > 0
                assert fields[data["field_order"][index - 1]]["fieldtype"] == "Section Break"
    profile = json.loads((ROOT / "qorg/qorg/doctype/experience_profile/experience_profile.json").read_text())
    assert sum(1 for row in profile["fields"] if row["fieldtype"] == "Column Break") >= 5


def test_experience_settings_validation_enforces_documented_cache_range():
    source = (ROOT / "qorg/qorg/doctype/experience_settings/experience_settings.py").read_text()
    assert "ttl < 60 or ttl > 300" in source
    profile = (ROOT / "qorg/qorg/doctype/experience_profile/experience_profile.py").read_text()
    assert "A Site Default profile cannot also be restricted to a Company" in profile
    assert "attention_providers  # noqa: F401" in profile


def test_smart_home_renders_server_counters_and_role_snapshot():
    source = (ROOT / "qorg/qorg/page/qorg_home/qorg_home.js").read_text()
    assert "config.module_counters?.[module.key]" in source
    assert "this.render_role_snapshot(config.role_snapshot)" in source


def test_profile_context_inheritance_and_diagnostics_contracts():
    profile = json.loads((ROOT / "qorg/qorg/doctype/experience_profile/experience_profile.json").read_text())
    fields = {row["fieldname"]: row for row in profile["fields"]}
    for fieldname in ("inherits_from", "language", "device_class", "status", "version", "card_variant", "mobile_layout", "show_mobile_navigation", "change_note", "last_validated_on", "validation_result"):
        assert fieldname in fields
    controller = (ROOT / "qorg/qorg/doctype/experience_profile/experience_profile.py").read_text()
    assert "_validate_inheritance" in controller
    assert "inheritance contains a cycle" in controller
    service = (ROOT / "qorg/qorg/experience/profile_service.py").read_text()
    assert "def _profile_chain" in service
    assert '"profile_chain"' in service
    api = (ROOT / "qorg/qorg/experience/api.py").read_text()
    assert "def preview_profile(" in api


def test_home_passes_language_device_context_and_company_gates_attention():
    home = (ROOT / "qorg/qorg/page/qorg_home/qorg_home.js").read_text()
    assert "language: frappe.boot?.lang" in home
    assert "device_class: this.get_device_class()" in home
    assert '__("Last updated")' in home
    providers = (ROOT / "qorg/qorg/experience/attention_providers.py").read_text()
    assert "document_company_keys" in providers
    assert 'project_company_map' in providers
    assert 'employee_company_map' in providers
    assert 'line_company' in providers


def test_profile_client_copies_presets_and_previews_persisted_configuration():
    script = (ROOT / "qorg/qorg/doctype/experience_profile/experience_profile.js").read_text()
    assert "get_preset_template" in script
    assert 'frm.clear_table("modules")' in script
    assert 'frm.add_child("modules")' in script
    assert "Preset copied. The rows are now independent and editable." in script
    assert "preview_profile" in script
    assert "Save the profile before previewing it" in script
    api = (ROOT / "qorg/qorg/experience/api.py").read_text()
    assert "def get_preset_template(" in api
    assert 'frappe.db.set_value(' in api
    assert '"last_validated_on"' in api
    assert '"validation_result"' in api


def test_mobile_navigation_is_profile_driven_bounded_and_accessible():
    home = (ROOT / "qorg/qorg/page/qorg_home/qorg_home.js").read_text()
    assert "render_mobile_navigation(config)" in home
    assert "show_mobile_navigation" in home
    assert ".filter((row) => row.show_on_mobile && row.route).slice(0, 5)" in home
    assert 'aria-label="${frappe.utils.escape_html(__("Primary workspace navigation"))}"' in home
    css = (ROOT / "qorg/public/css/qorg_smart_home.css").read_text()
    assert "env(safe-area-inset-bottom" in css
    assert "@media (max-width: 767px)" in css
    assert "min-block-size: 3.25rem" in css


def test_attention_provider_states_and_view_all_contract():
    engine = (ROOT / "qorg/qorg/experience/attention.py").read_text()
    for status in ('"ok" if rows else "empty"', '"restricted"', '"error"', '"unknown"'):
        assert status in engine
    assert '"provider_label"' in engine
    api = (ROOT / "qorg/qorg/experience/api.py").read_text()
    assert "def get_attention_items(" in api
    assert "limit=50" in api
    home = (ROOT / "qorg/qorg/page/qorg_home/qorg_home.js").read_text()
    assert "qorg-home-view-all" in home
    assert "show_all_attention" in home
    assert "Some attention sources are unavailable or restricted." in home



def test_batch26_resolver_batches_assignments_and_enforces_context():
    source=(ROOT/'qorg/qorg/experience/profile_service.py').read_text()
    assert 'def get_resolution_context(' in source
    assert 'Experience Profile User' in source and 'Experience Profile Role' in source
    assert 'filters={"parent": ["in", names]' in source
    assert source.count('frappe.get_all("Experience Profile User"') == 1
    assert 'row.language != context.get("language")' in source
    assert 'row.device_class != context.get("device_class")' in source
    assert 'enable_language_profiles' in source and 'enable_device_profiles' in source
    assert 'default_device_class' in source


def test_batch26_default_profile_uses_same_candidate_validation():
    source=(ROOT/'qorg/qorg/experience/profile_service.py').read_text()
    assert '_candidate_score(row, context=context' in source
    assert 'candidate.name == default_name' in source
    assert 'filters={"enabled": 1, "status": "Active"}' in source


def test_batch26_cache_is_versioned_contextual_bounded_and_fail_open():
    source=(ROOT/'qorg/qorg/experience/cache.py').read_text()
    for marker in ('qorg:experience:v2','roles_hash','language or "_"','device_class or "_"','expires_in_sec','max(60, min'):
        assert marker in source
    assert source.count('except Exception:') >= 4
    service=(ROOT/'qorg/qorg/experience/profile_service.py').read_text()
    assert 'build_payload_cache_key' in service and 'get_cached_payload' in service and 'set_cached_payload' in service


def test_batch26_realtime_invalidation_refreshes_open_surfaces_without_polling():
    cache=(ROOT/'qorg/qorg/experience/cache.py').read_text()
    header=(ROOT/'qorg/public/js/qorg_smart_header.js').read_text()
    home=(ROOT/'qorg/qorg/page/qorg_home/qorg_home.js').read_text()
    assert 'qorg_experience_config_changed' in cache
    assert 'after_commit=True' in cache
    assert 'qorg_experience_config_changed' in header and 'qorg_experience_config_changed' in home
    assert 'setInterval' not in header and 'MutationObserver' not in header


def test_batch26_empty_provider_configuration_is_not_replaced_by_defaults():
    engine=(ROOT/'qorg/qorg/experience/attention.py').read_text()
    home=(ROOT/'qorg/qorg/experience/home_service.py').read_text()
    api=(ROOT/'qorg/qorg/experience/api.py').read_text()
    assert 'list(_PROVIDERS) if provider_config is None else provider_config' in engine
    assert 'if provider_config is None:' in home
    assert 'if provider_config is None:' in api
    assert 'if experience.get("sections", {}).get("attention")' in home


def test_batch26_presentation_settings_have_runtime_consumers():
    home=(ROOT/'qorg/qorg/page/qorg_home/qorg_home.js').read_text()
    css=(ROOT/'qorg/public/css/qorg_smart_home.css').read_text()
    for marker in ('data-qorg-density','data-qorg-card-variant','data-qorg-mobile-layout'):
        assert marker in home and marker in css


def test_batch26_smart_header_uses_standard_surfaces_and_stable_anchor():
    header=(ROOT/'qorg/public/js/qorg_smart_header.js').read_text()
    assert 'standardSearchControl' in header
    assert 'frappe.search?.show?.()' not in header
    assert 'frappe.core.doctype.user.user.switch_theme' in header
    assert 'localStorage.setItem("desk-theme"' not in header
    assert 'insertBefore(root, anchor)' in header
    assert 'root.hidden = !controls.length' in header
    assert 'MutationObserver' not in header and 'setInterval' not in header


def test_batch26_profile_status_is_authoritative_and_version_is_validated():
    controller=(ROOT/'qorg/qorg/doctype/experience_profile/experience_profile.py').read_text()
    metadata=json.loads((ROOT/'qorg/qorg/doctype/experience_profile/experience_profile.json').read_text())
    fields={row['fieldname']:row for row in metadata['fields']}
    assert 'self.enabled = 1 if self.status == "Active" else 0' in controller
    assert 're.fullmatch' in controller
    assert fields['enabled'].get('hidden') == 1 and fields['enabled'].get('read_only') == 1
    assert fields['owner_user']['label'] == 'Profile Administrator'

def test_batch26_cache_key_includes_site_company_and_user():
    s=(ROOT/'qorg/qorg/experience/cache.py').read_text(); assert 'frappe.local.site' in s and 'company or "_"' in s and 'user or "Guest"' in s

def test_batch26_cache_ttl_is_read_from_settings():
    s=(ROOT/'qorg/qorg/experience/cache.py').read_text(); assert 'getattr(settings, "cache_ttl", 120)' in s

def test_batch26_cache_payload_excludes_operational_attention():
    s=(ROOT/'qorg/qorg/experience/profile_service.py').read_text(); assert 'all_items' not in s and 'generated_at' not in s

def test_batch26_profile_preview_is_read_only_by_default():
    s=(ROOT/'qorg/qorg/experience/api.py').read_text(); assert 'record_validation: int = 0' in s and 'if int(record_validation or 0)' in s

def test_batch26_hidden_attention_skips_collection():
    s=(ROOT/'qorg/qorg/experience/home_service.py').read_text(); assert 'else {"total": 0' in s

def test_batch26_status_compatibility_field_is_not_user_editable():
    d=json.loads((ROOT/'qorg/qorg/doctype/experience_profile/experience_profile.json').read_text()); f=next(x for x in d['fields'] if x['fieldname']=='enabled'); assert f['hidden']==1 and f['read_only']==1

def test_batch26_profile_administrator_does_not_claim_permission_authority():
    d=json.loads((ROOT/'qorg/qorg/doctype/experience_profile/experience_profile.json').read_text()); f=next(x for x in d['fields'] if x['fieldname']=='owner_user'); assert 'does not grant access' in f['description']

def test_batch26_smart_header_avoids_duplicate_standard_search():
    s=(ROOT/'qorg/public/js/qorg_smart_header.js').read_text(); assert 'if (!standardSearchControl(bar))' in s

def test_batch26_smart_header_mobile_keeps_native_controls():
    s=(ROOT/'qorg/public/js/qorg_smart_header.js').read_text(); assert 'if (!isMobile) controls.push' in s

def test_batch26_theme_has_no_dom_only_fallback():
    s=(ROOT/'qorg/public/js/qorg_smart_header.js').read_text(); assert 'document.documentElement.setAttribute("data-theme"' not in s

def test_batch26_actions_refresh_after_configuration_change():
    s=(ROOT/'qorg/public/js/qorg_smart_header.js').read_text(); assert 'qorgQuickCreateAction?.refresh?.()' in s and 'qorgOpenAction?.refresh?.()' in s and 'qorgLanguageAction?.refresh?.()' in s

def test_batch26_hooks_load_runtime_before_smart_header():
    s=(ROOT/'qorg/hooks.py').read_text(); assert s.index('qorg_theme_runtime.js') < s.index('qorg_smart_header.js')


def test_batch26_rereview_provider_mode_preserves_inheritance_and_explicit_disable():
    metadata=json.loads((ROOT/'qorg/qorg/doctype/experience_profile/experience_profile.json').read_text())
    fields={row['fieldname']:row for row in metadata['fields']}
    assert fields['attention_provider_mode']['options'] == 'Inherit\nUse Configured Rows\nDisable All'
    service=(ROOT/'qorg/qorg/experience/profile_service.py').read_text()
    assert 'provider_mode == "Disable All"' in service
    assert 'provider_mode == "Use Configured Rows"' in service
    assert 'for ancestor in reversed(chain[:-1])' in service


def test_batch26_rereview_default_profile_can_be_scope_neutral_but_still_context_validated():
    source=(ROOT/'qorg/qorg/experience/profile_service.py').read_text()
    assert 'def _default_profile_valid' in source
    assert 'if row.company and row.company != context.get("company")' in source
    block=source[source.index('def _default_profile_valid'):source.index('def _candidate_rows')]
    assert 'is_site_default' not in block


def test_batch26_rereview_active_change_note_covers_children_and_scope():
    source=(ROOT/'qorg/qorg/doctype/experience_profile/experience_profile.py').read_text()
    assert 'def _active_configuration_changed' in source
    assert 'child_contracts' in source
    assert 'attention_providers' in source and 'modules' in source and 'roles' in source and 'users' in source


def test_batch26_rereview_search_detection_excludes_its_own_control():
    source=(ROOT/'qorg/public/js/qorg_smart_header.js').read_text()
    assert '!node.closest(`#${ROOT_ID}`)' in source


def test_batch26_rereview_attention_queries_are_bounded_and_batch_company_scoped():
    context=(ROOT/'qorg/qorg/experience/context.py').read_text()
    providers=(ROOT/'qorg/qorg/experience/attention_providers.py').read_text()
    assert 'MAX_CANDIDATES = 250' in context
    assert 'document_company_keys' in context
    assert 'project_company_map' in context and 'employee_company_map' in context
    assert 'limit_page_length=0' not in context and 'limit_page_length=0' not in providers
    assert 'candidate_limit(context["limit"])' in providers

def test_batch26_v12_settings_layout_merges_performance_into_safety():
    data=json.loads((ROOT/'qorg/qorg/doctype/experience_settings/experience_settings.json').read_text())
    order=data['field_order']
    assert 'performance_section' not in order
    segment=order[order.index('fallback_section'):order.index('context_section')]
    assert segment == ['fallback_section','safe_fallback','fallback_column','diagnostics_enabled','safety_column_3','cache_ttl']


def test_batch26_v12_profile_identity_and_presentation_are_balanced():
    data=json.loads((ROOT/'qorg/qorg/doctype/experience_profile/experience_profile.json').read_text())
    order=data['field_order']
    identity=order[order.index('identity_section'):order.index('scope_section')]
    presentation=order[order.index('presentation_section'):order.index('home_visibility_section')]
    assert identity == ['identity_section','profile_name','preset','identity_column_2','status','priority','enabled','identity_column_3','version','owner_user']
    assert presentation == ['presentation_section','landing_workspace','density','presentation_column_2','theme_mode','card_variant','presentation_column_3','mobile_layout','show_mobile_navigation']


def test_batch26_v12_visible_grid_width_never_exceeds_eight():
    root=ROOT/'qorg/qorg/doctype'
    for path in root.glob('experience_*/*.json'):
        data=json.loads(path.read_text())
        if data.get('istable'):
            assert sum(int(row.get('columns') or 0) for row in data.get('fields') or [] if row.get('in_list_view')) <= 8


def test_batch26_v12_default_theme_has_a_runtime_consumer_and_respects_user_choice():
    source=(ROOT/'qorg/qorg/page/qorg_home/qorg_home.js').read_text()
    assert 'apply_default_theme(presentation.theme_mode)' in source
    assert 'userMode !== "Automatic"' in source
    assert 'frappe.core.doctype.user.user.switch_theme' in source


def test_batch26_v12_dark_state_surfaces_use_semantic_color_mix():
    css=(ROOT/'qorg/public/css/qorg_smart_home.css').read_text()
    assert 'Batch 26 v1.2 semantic state surfaces' in css
    assert 'var(--fg-color)' in css
    assert 'color-mix(in srgb, var(--orange-500' in css
    assert 'color-mix(in srgb, var(--green-500' in css


def test_batch26_v12_preflight_enforces_compatibility_contract():
    source=(ROOT/'qorg/run_experience_preflight.py').read_text()
    assert 'compatibility.json' in source
    assert 'Version(str(installed)).major == 16' in source
    assert 'version_issues' in source


def test_batch26_v12_cache_adr_describes_implemented_cache():
    source=(ROOT/'qorg/qorg/experience/ADR-009-config-cache.md').read_text()
    assert 'site, company, user, roles hash, language, device class' in source
    assert '60-300 seconds' in source
    assert 'fail-open' in source

def test_batch26_v13_experience_settings_have_professional_first_install_defaults():
    data=json.loads((ROOT/'qorg/qorg/doctype/experience_settings/experience_settings.json').read_text())
    fields={row['fieldname']:row for row in data['fields']}
    expected={
        'enabled':'1','safe_fallback':'1','diagnostics_enabled':'0','cache_ttl':'120',
        'enable_language_profiles':'1','enable_device_profiles':'1','default_device_class':'Desktop',
        'max_inheritance_depth':'5','show_company_selector':'1','show_quick_actions':'1',
        'show_open_items':'1','show_attention_center':'1',
    }
    for fieldname,value in expected.items(): assert fields[fieldname].get('default') == value


def test_batch26_v13_profile_defaults_are_responsive_professional_and_complete():
    data=json.loads((ROOT/'qorg/qorg/doctype/experience_profile/experience_profile.json').read_text())
    fields={row['fieldname']:row for row in data['fields']}
    expected={
        'preset':'Nonprofit and Grants','status':'Active','priority':'100','version':'1.0',
        'owner_user':'__user','is_site_default':'0','language':'Any','device_class':'Any',
        'density':'Comfortable','theme_mode':'System','card_variant':'Elevated',
        'mobile_layout':'Responsive Grid','show_mobile_navigation':'1',
        'show_company_selector':'Show','show_quick_actions':'Show','show_open_items':'Show',
        'show_attention_center':'Show','attention_provider_mode':'Use Configured Rows',
    }
    for fieldname,value in expected.items(): assert fields[fieldname].get('default') == value
    assert fields['language']['options'].splitlines()[0] == 'Any'
    assert fields['profile_name'].get('default') in (None, '')
    assert fields['change_note'].get('default') in (None, '')


def test_batch26_v13_first_install_provisioning_is_idempotent_and_preserves_existing_setup():
    source=(ROOT/'qorg/qorg/experience/provisioning.py').read_text()
    assert 'DEFAULT_PROFILE_NAME = "Standard Organization Experience"' in source
    assert 'DEFAULT_PRESET = "Nonprofit and Grants"' in source
    assert 'if existing_profiles or configured_profile:' in source
    assert '"status": "preserved"' in source
    assert '"card_variant": "Elevated"' in source
    assert '"mobile_layout": "Responsive Grid"' in source
    assert '"theme_mode": "System"' in source
    assert 'attention_providers  # noqa: F401' in source
    hooks=(ROOT/'qorg/hooks.py').read_text()
    assert 'qorg.qorg.experience.provisioning.provision_experience_defaults' in hooks
    assert 'for _qorg_lifecycle_hooks in (after_install, after_migrate)' in hooks


def test_batch26_v13_design_system_visual_fields_already_have_defaults():
    path=ROOT/'qorg/qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.json'
    data=json.loads(path.read_text())
    visual_types={'Color','Int','Float','Select','Check'}
    missing=[row['fieldname'] for row in data['fields'] if row.get('fieldtype') in visual_types and row.get('default') in (None,'')]
    assert missing == []
    fields={row['fieldname']:row for row in data['fields']}
    assert fields['primary_color']['default'] == '#137690'
    assert fields['secondary_color']['default'] == '#CBAE66'
    assert fields['desk_dark_page_bg']['default'] == '#1F2329'
    assert fields['desk_light_page_bg']['default'] == '#F7F8FA'
    assert fields['font_size_base']['default'] == '14'
    assert fields['font_size_h1']['default'] == '32'
    assert fields['web_field_height']['default'] == '44'
    assert fields['web_button_height']['default'] == '44'

def test_batch26_v14_every_experience_operational_field_has_documentation():
    root=ROOT/'qorg/qorg/doctype'
    exclusions={'effective_from','effective_to','change_note','last_validated_on','validation_result','roles','users','modules','attention_providers'}
    for path in root.glob('experience_*/*.json'):
        data=json.loads(path.read_text())
        for row in data.get('fields') or []:
            if row.get('fieldtype') in {'Section Break','Column Break','Tab Break','HTML'} or row.get('fieldname') in exclusions:
                continue
            assert row.get('label'), f"{data['name']}.{row.get('fieldname')} missing label"
            assert row.get('description'), f"{data['name']}.{row.get('fieldname')} missing description"


def test_batch26_v14_required_fields_and_numeric_guards_match_contract():
    profile=json.loads((ROOT/'qorg/qorg/doctype/experience_profile/experience_profile.json').read_text())
    fields={row['fieldname']:row for row in profile['fields']}
    for name in ('profile_name','status','priority','version','device_class','density','theme_mode','card_variant','mobile_layout','attention_provider_mode'):
        assert fields[name].get('reqd') == 1
    settings=json.loads((ROOT/'qorg/qorg/doctype/experience_settings/experience_settings.json').read_text())
    sfields={row['fieldname']:row for row in settings['fields']}
    for name in ('cache_ttl','default_device_class','max_inheritance_depth'):
        assert sfields[name].get('reqd') == 1
    controller=(ROOT/'qorg/qorg/doctype/experience_profile/experience_profile.py').read_text()
    assert 'Priority must be between 0 and 10000.' in controller
    assert 'Only one active Site Default profile is allowed.' in controller
    assert 'Experience Profile Module Sequence cannot be negative.' in controller
    assert 'Attention Provider Sequence cannot be negative.' in controller
    settings_controller=(ROOT/'qorg/qorg/doctype/experience_settings/experience_settings.py').read_text()
    assert 'Maximum Profile Inheritance Depth must be between 1 and 10.' in settings_controller
    assert 'Default Experience Profile must be active.' in settings_controller


def test_batch26_v14_contextual_blanks_are_intentional_not_missing_defaults():
    profile=json.loads((ROOT/'qorg/qorg/doctype/experience_profile/experience_profile.json').read_text())
    fields={row['fieldname']:row for row in profile['fields']}
    for name in ('company','effective_from','effective_to','inherits_from','landing_workspace'):
        assert fields[name].get('default') in (None,'')
    assert fields['profile_name'].get('default') in (None,'')
    assert fields['owner_user'].get('default') == '__user'
    assert fields['is_site_default'].get('default') == '0'
    assert fields['language'].get('default') == 'Any'
    assert fields['device_class'].get('default') == 'Any'


def test_batch26_v14_design_system_blank_text_defaults_are_only_framework_font_overrides():
    data=json.loads((ROOT/'qorg/qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.json').read_text())
    blanks=[row['fieldname'] for row in data['fields'] if row.get('fieldtype')=='Data' and row.get('default') in (None,'')]
    assert sorted(blanks) == ['arabic_font_family','font_stylesheet_url','primary_font_family']
    fields={row['fieldname']:row for row in data['fields']}
    assert fields['font_source']['default'] == 'Frappe Default'


def test_batch26_v14_default_profile_form_copies_rows_before_save():
    js=(ROOT/'qorg/qorg/doctype/experience_profile/experience_profile.js').read_text()
    api=(ROOT/'qorg/qorg/experience/api.py').read_text()
    assert 'async onload(frm)' in js
    assert 'apply_professional_defaults(frm)' in js
    assert 'get_default_profile_rows' in js and 'get_default_profile_rows' in api
    assert 'frm.add_child("modules")' in js
    assert 'frm.add_child("attention_providers")' in js

def test_batch26_v15_default_profile_does_not_inherit_user_default_company():
    source=(ROOT/'qorg/qorg/experience/provisioning.py').read_text()
    assert 'frappe.new_doc(PROFILE)' not in source
    assert 'frappe.get_doc({' in source
    assert '"doctype": PROFILE' in source
    assert 'doc.company = None' in source
    assert 'doc.is_site_default = 1' in source

def test_batch26_v16_provisioning_flag_clears_company_in_before_validate():
    provisioning=(ROOT/'qorg/qorg/experience/provisioning.py').read_text()
    controller=(ROOT/'qorg/qorg/doctype/experience_profile/experience_profile.py').read_text()
    assert 'doc.flags.qorg_provisioning_site_default = True' in provisioning
    assert 'def before_validate(self):' in controller
    assert 'self.flags.get("qorg_provisioning_site_default")' in controller
    assert 'self.company = None' in controller
    assert controller.index('def before_validate(self):') < controller.index('def validate(self):')
