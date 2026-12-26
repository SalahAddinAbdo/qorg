frappe.query_reports["Policy Compliance"] = {
  filters: [
    { fieldname: "policy_rule", label: __("Policy Rule"), fieldtype: "Link", options: "Procurement Policy Rule" },
    { fieldname: "procurement_method", label: __("Procurement Method"), fieldtype: "Link", options: "Procurement Method" },
    { fieldname: "status", label: __("Status"), fieldtype: "Data" }
  ]
};
