frappe.query_reports["Technical Analysis"] = {
  filters: [
    { fieldname: "procurement_process", label: __("Procurement Process"), fieldtype: "Link", options: "Procurement Process" },
    { fieldname: "supplier", label: __("Supplier"), fieldtype: "Link", options: "Supplier" },
    { fieldname: "result", label: __("Result"), fieldtype: "Data" }
  ]
};
