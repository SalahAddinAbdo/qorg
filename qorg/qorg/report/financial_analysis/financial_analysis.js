frappe.query_reports["Financial Analysis"] = {
  filters: [
    { fieldname: "procurement_process", label: __("Procurement Process"), fieldtype: "Link", options: "Procurement Process" },
    { fieldname: "supplier", label: __("Supplier"), fieldtype: "Link", options: "Supplier" }
  ]
};
