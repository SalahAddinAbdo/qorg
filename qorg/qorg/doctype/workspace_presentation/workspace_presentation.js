frappe.ui.form.on('Workspace Presentation Metric', {
 doctype_name(frm,cdt,cdn){set_filter_options(cdt,cdn)},
 form_render(frm,cdt,cdn){set_filter_options(cdt,cdn)}
});
function set_filter_options(cdt,cdn){const row=locals[cdt][cdn];if(!row.doctype_name)return;frappe.model.with_doctype(row.doctype_name,()=>{const meta=frappe.get_meta(row.doctype_name);const options=[{value:'name',label:__('ID')}].concat(meta.fields.filter(f=>f.fieldname&&!['Section Break','Column Break','Tab Break','HTML','Button','Table'].includes(f.fieldtype)).map(f=>({value:f.fieldname,label:__(f.label||f.fieldname),description:f.fieldtype})));const grid=cur_frm.fields_dict.metrics?.grid;grid?.get_field('filter_1_field')?.set_data(options);grid?.get_field('filter_2_field')?.set_data(options);});}
