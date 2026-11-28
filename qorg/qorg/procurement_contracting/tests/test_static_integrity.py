

def test_supplier_portal_archive_is_controlled_from_buying_settings():
 from pathlib import Path
 root=Path(__file__).resolve().parents[4]
 settings=(root/'qorg/qorg/procurement_contracting/settings.py').read_text()
 page=(root/'qorg/www/procurement/index.py').read_text()
 template=(root/'qorg/www/procurement/index.html').read_text()
 for fieldname in ('show_closed_procurement_notices','closed_procurement_limit','show_closed_procurement_empty_state'):
  assert fieldname in settings
 assert '"module": "QOrg"' in settings
 assert '"is_system_generated": 1' in settings
 assert 'qorg_closed_procurement_limit' in page
 assert 'show_closed_section' in template and 'show_closed_empty_state' in template


def test_supplier_portal_archive_layout_and_master_switch_are_consistent():
 from pathlib import Path
 root=Path(__file__).resolve().parents[4]
 settings=(root/'qorg/qorg/procurement_contracting/settings.py').read_text()
 page=(root/'qorg/www/procurement/index.py').read_text()
 assert 'procurement_listing_section' in settings
 assert 'procurement_listing_column' in settings
 assert '"evaluation_section", "Submission and Evaluation Defaults", "Section Break", "qorg_show_closed_procurement_empty_state"' in settings
 assert 'context.portal_enabled = bool(cint(' in page
 assert 'if not context.portal_enabled:' in page


def test_buying_settings_defaults_are_operationally_initialized():
 from pathlib import Path
 root=Path(__file__).resolve().parents[4]
 source=(root/'qorg/qorg/procurement_contracting/settings.py').read_text()
 for marker in ('default_technical_weight', 'default_financial_weight', 'default_technical_threshold', 'maximum_attachment_size_mb'):
  assert marker in source
 assert 'bootstrap_single_defaults_once(' in source
 assert 'marker_field="qorg_settings_defaults_version"' in source


def test_buying_settings_legacy_zero_state_gets_one_time_defaults():
 from pathlib import Path
 root=Path(__file__).resolve().parents[4]
 source=(root/'qorg/qorg/procurement_contracting/settings.py').read_text()
 assert 'qorg_settings_defaults_version' in source
 assert 'bootstrap_single_defaults_once(' in source
 for fieldname in ('qorg_enable_extended_procurement','qorg_enable_procurement_portal','qorg_enable_supplier_registration','qorg_enable_two_envelope','qorg_enable_contract_management'):
  assert fieldname in source
