from qorg.qorg.enterprise_foundation.feature_gates import company_gate_enabled
from qorg.qorg.cost_distribution.gl import split_gl_map
class ExpenseClaimCostDistributionMixin:
    def get_gl_dict(self, args, account_currency=None, item=None):
        if (item and item.get("doctype")=="Expense Claim Detail" and item.get("parent")==self.name
                and item.get("name")):
            args=dict(args)
            if self.get("custom_cost_distributions") and not args.get("voucher_detail_no"):
                args["voucher_detail_no"]=item.name
            line=item.get("budget_line") or item.get("qorg_budget_line") or self.get("budget_line") or self.get("qorg_budget_line")
            if line and not args.get("budget_line"):
                args["budget_line"]=line
        return super().get_gl_dict(args,account_currency=account_currency,item=item)

    def get_gl_entries(self):
        if not company_gate_enabled(self, "enable_transaction_cost_distribution"):
            return super().get_gl_entries()
        return split_gl_map(self,super().get_gl_entries())
