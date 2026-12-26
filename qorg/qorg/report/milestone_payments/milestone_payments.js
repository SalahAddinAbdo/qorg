frappe.query_reports["Milestone Payments"] = {
  filters: [
    { fieldname: "parent", label: __("Contract"), fieldtype: "Link", options: "Contract" }
  ]
};
