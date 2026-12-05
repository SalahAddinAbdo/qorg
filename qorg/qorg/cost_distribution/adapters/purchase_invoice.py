from qorg.qorg.enterprise_foundation.feature_gates import company_gate_enabled
from qorg.qorg.cost_distribution.gl import split_gl_map


class PurchaseInvoiceCostDistributionMixin:
    def get_gl_entries(self, inventory_account_map=None):
        if not company_gate_enabled(self, "enable_transaction_cost_distribution"):
            return super().get_gl_entries(inventory_account_map)
        return split_gl_map(self, super().get_gl_entries(inventory_account_map))
