from pathlib import Path

ROOT = Path(__file__).parents[3]


def test_system_settings_field_and_hooks():
    settings = (ROOT / "qorg" / "attachment_policy" / "settings.py").read_text()
    hooks = (ROOT / "hooks.py").read_text()
    assert '"System Settings"' in settings
    assert '"fieldname": FIELDNAME' in settings
    assert '"default": "0"' in settings
    assert '"insert_after": "allow_guests_to_upload_files"' in settings
    assert "frappe.handler.upload_file" in hooks
    assert "/assets/qorg/js/attachment_public_policy.js" in hooks
    assert "provision_attachment_policy_settings" in hooks


def test_upload_wrapper_preserves_frappe_and_forces_public_only_when_enabled():
    source = (ROOT / "qorg" / "attachment_policy" / "upload.py").read_text()
    assert "from frappe.handler import upload_file as frappe_upload_file" in source
    assert "if force_public_attachments_enabled():" in source
    assert "frappe.form_dict.is_private = 0" in source
    assert "return frappe_upload_file()" in source


def test_client_policy_wraps_frappe_uploader_without_dom_observer():
    source = (ROOT / "public" / "js" / "attachment_public_policy.js").read_text()
    assert "qorg_force_public_attachments" in source
    assert "class QOrgPublicFileUploader extends OriginalFileUploader" in source
    assert "make_attachments_public: true" in source
    assert "allow_toggle_private: false" in source
    assert "frappe.ui.FileUploader = QOrgPublicFileUploader" in source
    assert "MAX_ATTEMPTS = 20" in source
    assert "RETRY_DELAY_MS = 250" in source
    assert "MutationObserver" not in source
    assert "querySelector" not in source


def test_client_wrapper_preserves_frappe_upload_options_registry():
    source = (ROOT / "public" / "js" / "attachment_public_policy.js").read_text()
    assert 'Object.defineProperty(QOrgPublicFileUploader, "UploadOptions"' in source
    assert "return OriginalFileUploader.UploadOptions" in source
    assert "OriginalFileUploader.UploadOptions = value" in source
