import frappe
from frappe.model.document import Document

from qorg.qorg.enterprise_foundation.permissions import require_administrator
from qorg.qorg.enterprise_foundation.features import validate_feature_rows


class FeatureControlCenter(Document):
    def before_load(self):
        require_administrator()

    def validate(self):
        require_administrator()
        validate_feature_rows(self.get("site_features"))

    def on_update(self):
        require_administrator()
