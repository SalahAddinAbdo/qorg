(() => {
 const iconOptions=()=>{const sprite=document.querySelector('#icon-symbols,#lucide-sprite');return sprite?[...sprite.querySelectorAll('symbol')].map(x=>x.id).sort():[]};
 const setIcons=frm=>{const icons=iconOptions();frm.set_df_property('icon','options',icons);['actions','metrics'].forEach(table=>frm.fields_dict[table]?.grid?.get_field('icon')?.set_data?.(icons));};
 frappe.ui.form.on('Workspace Presentation',{refresh(frm){setIcons(frm);}});
 frappe.ui.form.on('Workspace Presentation Action',{action_type(frm,cdt,cdn){const row=locals[cdt][cdn];const map={'New Document':'DocType','Open List':'DocType','Open Report':'Report','Open Page':'Page','Open Workspace':'Workspace'};frappe.model.set_value(cdt,cdn,'reference_doctype',map[row.action_type]||'');if(row.action_type==='Route')frappe.model.set_value(cdt,cdn,'reference','');}});
})();
