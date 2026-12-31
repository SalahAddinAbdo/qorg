frappe.provide('qorg.procurement');
// The server is authoritative. Do not add nominal amounts from different currencies.
qorg.procurement.recalculate_estimates = async function(frm) {
 const seq = frm.__qorg_estimate_seq = (frm.__qorg_estimate_seq || 0) + 1;
 if (frm.doc.material_request_type !== 'Purchase' || frm.doc.docstatus !== 0 || !frm.doc.company || !frm.doc.transaction_date) return;
 const items = (frm.doc.items || []).map(row => ({
  name: row.name, qty: row.qty, rate: row.rate,
  custom_estimated_unit_cost: row.custom_estimated_unit_cost,
  custom_estimate_currency: row.custom_estimate_currency
 }));
 try {
  const response = await frappe.call({
   method: 'qorg.qorg.procurement_contracting.estimate_preview.preview_request_estimates',
   args: { company: frm.doc.company, transaction_date: frm.doc.transaction_date, items: JSON.stringify(items) }
  });
  if (seq !== frm.__qorg_estimate_seq || frm.doc.docstatus !== 0 || frm.doc.material_request_type !== 'Purchase') return;
  const result = response.message;
  if (!result || result.rows.length !== items.length) return;
  result.rows.forEach((estimate, index) => {
   const row = (frm.doc.items || [])[index];
   if (!row || row.name !== items[index].name) return;
   const values = {
    custom_estimated_amount: estimate.transaction_amount,
    custom_estimate_exchange_rate: estimate.conversion_rate,
    custom_estimated_base_amount: estimate.base_amount,
    custom_estimate_base_currency: estimate.company_currency
   };
   Object.entries(values).forEach(([field, value]) => {
    if (row[field] !== value) frappe.model.set_value(row.doctype, row.name, field, value);
   });
  });
  if (frm.doc.custom_estimated_procurement_value !== result.total) frm.set_value('custom_estimated_procurement_value', result.total);
 } catch (_) {
  // Missing rates are reported by the server. The save will validate again.
  if (seq === frm.__qorg_estimate_seq && frm.doc.docstatus === 0) {
   frm.set_value('custom_estimated_procurement_value', null);
   (frm.doc.items || []).forEach(row => {
    ['custom_estimate_exchange_rate', 'custom_estimated_base_amount', 'custom_estimated_amount'].forEach(field =>
     frappe.model.set_value(row.doctype, row.name, field, null));
   });
  }
 }
};
frappe.ui.form.on('Material Request',{refresh(frm){frm.__qorg_estimate_seq=(frm.__qorg_estimate_seq||0)+1;if(frm.doc.docstatus!==1||frm.doc.material_request_type!=='Purchase')return;frappe.call({method:'qorg.qorg.procurement_contracting.actions.get_procurement_action_state',args:{material_request:frm.doc.name}}).then(r=>{const s=r.message||{};if(s.expected_action==='Create Procurement Process'){frm.add_custom_button(s.existing_procurement_process?__('Open Procurement Process'):__('Create Procurement Process'),()=>{if(s.existing_procurement_process){frappe.set_route('Form','Procurement Process',s.existing_procurement_process);return;}frappe.call({method:'qorg.qorg.procurement_contracting.actions.create_or_open_procurement_process',args:{material_request:frm.doc.name},freeze:true}).then(x=>frappe.set_route('Form','Procurement Process',x.message));},__('Procurement'));}});},validate(frm){frm.__qorg_estimate_seq=(frm.__qorg_estimate_seq||0)+1;},company(frm){qorg.procurement.recalculate_estimates(frm);},transaction_date(frm){qorg.procurement.recalculate_estimates(frm);}});
frappe.ui.form.on('Material Request Item',{qty(frm){qorg.procurement.recalculate_estimates(frm);},custom_estimated_unit_cost(frm){qorg.procurement.recalculate_estimates(frm);},custom_estimate_currency(frm){qorg.procurement.recalculate_estimates(frm);},rate(frm){qorg.procurement.recalculate_estimates(frm);},items_add(frm){qorg.procurement.recalculate_estimates(frm);},items_remove(frm){qorg.procurement.recalculate_estimates(frm);}});


qorg.procurement.sync_material_issue_context=function(frm){
 const is_issue=frm.doc.material_request_type==='Material Issue';
 const is_employee=is_issue&&frm.doc.custom_recipient_type==='Employee';
 const fields=['custom_issue_usage_type','custom_issue_purpose','custom_workplan_activity','custom_delivery_location','custom_recipient_type','custom_recipient_employee','custom_required_delivery_date','custom_return_expected','custom_expected_return_date','custom_issue_status'];
 fields.forEach(fieldname=>frm.toggle_display(fieldname,is_issue));
 frm.toggle_reqd('custom_issue_usage_type',is_issue);
 frm.toggle_reqd('custom_issue_purpose',is_issue&&!!frm.doc.custom_issue_usage_type);
 frm.toggle_reqd('custom_recipient_type',is_issue);
 frm.toggle_display('custom_recipient_employee',is_employee);
 frm.toggle_reqd('custom_recipient_employee',is_employee);
 if(!is_issue){fields.forEach(fieldname=>{if(fieldname!=='custom_issue_status'&&frm.doc[fieldname])frm.set_value(fieldname,null);});}
 if(!is_employee&&frm.doc.custom_recipient_employee)frm.set_value('custom_recipient_employee',null);
};
frappe.ui.form.on('Material Request',{
 onload_post_render(frm){qorg.procurement.sync_material_issue_context(frm);},
 material_request_type(frm){qorg.procurement.sync_material_issue_context(frm);qorg.procurement.recalculate_estimates(frm);},
 custom_recipient_type(frm){qorg.procurement.sync_material_issue_context(frm);},
 custom_issue_usage_type(frm){qorg.procurement.sync_material_issue_context(frm);}
});
