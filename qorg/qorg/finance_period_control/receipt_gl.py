"""Preserve the native receipt item identity before ERPNext merges GL rows."""

class PurchaseReceiptGLReferenceMixin:
    def get_gl_dict(self, args, account_currency=None, item=None):
        # Some v16 inward stock paths supply item but no voucher_detail_no.
        # Retain explicit references and never attribute a header-only GL leg.
        if (item and item.get("doctype") == "Purchase Receipt Item"
                and item.get("parent") == self.name and item.get("name")
                and not args.get("voucher_detail_no") and item.get("budget_line")):
            args = dict(args, voucher_detail_no=item.name)
        return super().get_gl_dict(args, account_currency=account_currency, item=item)
