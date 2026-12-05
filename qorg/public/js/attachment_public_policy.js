(() => {
  "use strict";

  const MAX_ATTEMPTS = 20;
  const RETRY_DELAY_MS = 250;

  function install(attempt = 0) {
    if (!window.frappe || !frappe.boot || !frappe.boot.qorg_force_public_attachments) return;

    const OriginalFileUploader = frappe.ui && frappe.ui.FileUploader;
    if (!OriginalFileUploader) {
      if (attempt < MAX_ATTEMPTS) {
        setTimeout(() => install(attempt + 1), RETRY_DELAY_MS);
      }
      return;
    }
    if (OriginalFileUploader.__qorgPublicPolicyWrapped) return;

    class QOrgPublicFileUploader extends OriginalFileUploader {
      constructor(options = {}) {
        super({
          ...options,
          make_attachments_public: true,
          allow_toggle_private: false,
        });
      }
    }

    Object.defineProperty(QOrgPublicFileUploader, "__qorgPublicPolicyWrapped", {
      value: true,
    });
    Object.defineProperty(QOrgPublicFileUploader, "UploadOptions", {
      get() {
        return OriginalFileUploader.UploadOptions;
      },
      set(value) {
        OriginalFileUploader.UploadOptions = value;
      },
    });

    frappe.ui.FileUploader = QOrgPublicFileUploader;
  }

  install();
})();
