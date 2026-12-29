function refresh_qorg_budget_position(frm) {
  const field = frm.get_field("budget_position_html");
  if (!field || frm.is_new()) return;
  const name = frm.doc.name;
  const request = (frm._budget_position_request || 0) + 1;
  frm._budget_position_request = request;
  const wrapper = field.$wrapper;
  const escape = frappe.utils.escape_html;
  wrapper.text(__("Calculating budget position..."));
  frappe.call({
    method: "qorg.qorg.finance_period_control.budget_position.get_budget_position",
    args: {budget_line: name},
    callback(r) {
      if (frm.doc.name !== name || frm._budget_position_request !== request || !r.message) return;
      const d = r.message;
      const rows = [
        ["Approved Budget", "approved_budget"],
        ["Posted Actual (GL)", "posted_actual"],
        ["Remaining after Actual", "remaining_after_actual"],
        ["Open Commitment", "open_commitment"],
        ["Receipt GL Coverage of Commitments", "receipt_gl_coverage"],
        ["Pending Expense Claims", "pending_expense_claims"],
        ["Approved Unposted Service Allowances", "pending_service_accruals"],
        ["Approved Unposted Shared Costs", "pending_shared_costs"],
        ["Expected Additional Spending", "expected_additional"],
        ["Available after Expected Spending", "available_after_expected"]
      ];
      wrapper.html(
        '<p class="text-muted">' + escape(__("All project posting dates; company currency. Forecast covers tracked commitments, saved pending claims, approved unposted service allowances and shared cost allocations.")) + '</p>' +
        '<p class="text-warning">' + escape(__("Receipt recognition is deducted from open commitments only where exact row and budget dimensions can be verified. Unmatched receipt GL requires review.")) + '</p>' +
        (d.partial ? '<p class="text-warning">' + escape(__("Partial total: some detailed budget lines are not accessible.")) + '</p>' : '') +
        '<table class="table table-bordered"><tbody>' + rows.map(([label,key]) =>
          '<tr><th scope="row">' + escape(__(label)) + '</th><td class="text-right">' +
          escape(format_currency(d[key], d.currency)) + '</td></tr>').join("") +
        '</tbody></table><p class="text-muted">' + escape(__("Calculated on")) + ': ' +
        escape(d.calculated_on) + '</p>');
    },
    error() {
      if (frm.doc.name === name && frm._budget_position_request === request)
        wrapper.text(__("Budget position could not be calculated. Refresh to retry."));
    }
  });
}

frappe.ui.form.on("Budget Line", {
  refresh(frm) {
    if (frm.is_new()) return;
    refresh_qorg_budget_position(frm);
    frm.add_custom_button(__("Refresh Budget Position"), () => refresh_qorg_budget_position(frm), __("Budget"));
    if (!frm.doc.is_group) {
      frm.add_custom_button(__("Refresh Projection"), () => {
        frappe.call({method:"qorg.qorg.finance_period_control.projection.refresh_projection",args:{budget_line:frm.doc.name},freeze:true,callback:()=>frm.reload_doc()});
      }, __("Budget"));
    }
  }
});

// The worker updates stored fields even if no form is open. A subscribed form
// can reload safely when clean; never discard edits on a dirty form.
frappe.realtime.on("qorg_budget_position_updated", (data) => {
  const frm = cur_frm;
  if (!frm || frm.doctype !== "Budget Line" || frm.doc.name !== data.budget_line) return;
  if (frm.is_dirty()) {
    refresh_qorg_budget_position(frm);
  } else {
    frm.reload_doc();
  }
});
