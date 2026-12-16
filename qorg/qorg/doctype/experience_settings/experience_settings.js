/* Experience Settings: bind the proven Workspace Presentation Metric editor to each page metrics grid. */
frappe.ui.form.on("Workspace Presentation Metric", {
  doctype_name(frm, cdt, cdn) {
    frappe.model.set_value(cdt, cdn, "filter_1_field", "");
    frappe.model.set_value(cdt, cdn, "filter_2_field", "");
    experience_set_filter_options(frm, cdt, cdn);
    qorg_dynamic_filter_value.refresh(frm, locals[cdt][cdn].parentfield, cdt, cdn);
  },
  form_render(frm, cdt, cdn) {
    experience_set_filter_options(frm, cdt, cdn);
    qorg_dynamic_filter_value.refresh(frm, locals[cdt][cdn].parentfield, cdt, cdn);
  },
  filter_1_field(frm, cdt, cdn) {
    experience_set_default_operator(cdt, cdn, 1);
    qorg_dynamic_filter_value.field_changed(frm, locals[cdt][cdn].parentfield, cdt, cdn, 1);
  },
  filter_1_operator(frm, cdt, cdn) {
    qorg_dynamic_filter_value.refresh(frm, locals[cdt][cdn].parentfield, cdt, cdn);
  },
  filter_2_field(frm, cdt, cdn) {
    experience_set_default_operator(cdt, cdn, 2);
    qorg_dynamic_filter_value.field_changed(frm, locals[cdt][cdn].parentfield, cdt, cdn, 2);
  },
  filter_2_operator(frm, cdt, cdn) {
    qorg_dynamic_filter_value.refresh(frm, locals[cdt][cdn].parentfield, cdt, cdn);
  }
});

function experience_set_default_operator(cdt, cdn, index) {
  const row = locals[cdt][cdn];
  const fieldname = `filter_${index}_field`;
  const operator = `filter_${index}_operator`;
  if (row[fieldname] && !row[operator]) {
    frappe.model.set_value(cdt, cdn, operator, "Equals");
  }
}

function experience_filterable_fields(doctype_name) {
  const meta = frappe.get_meta(doctype_name);
  const excluded = new Set([
    "Section Break", "Column Break", "Tab Break", "HTML", "Button",
    "Table", "Table MultiSelect", "Image", "Fold", "Heading"
  ]);
  return [{ value: "name", label: __("ID"), description: __("Document ID") }].concat(
    (meta.fields || [])
      .filter((df) => df.fieldname && !excluded.has(df.fieldtype) && !df.hidden)
      .map((df) => ({
        value: df.fieldname,
        label: __(df.label || df.fieldname),
        description: `${df.fieldtype} · ${df.fieldname}`
      }))
  );
}

function experience_set_control_data(control, options) {
  if (!control) return;
  if (typeof control.set_data === "function") control.set_data(options);
  else {
    control.df.options = options;
    control.refresh?.();
  }
}

function experience_set_filter_options(frm, cdt, cdn) {
  const row = locals[cdt][cdn];
  if (!row?.doctype_name) return;

  frappe.model.with_doctype(row.doctype_name, () => {
    const options = experience_filterable_fields(row.doctype_name);
    const grid = frm.fields_dict[row.parentfield]?.grid;
    const grid_row = grid?.grid_rows_by_docname?.[cdn];

    ["filter_1_field", "filter_2_field"].forEach((fieldname) => {
      const dialog_control = grid_row?.get_field?.(fieldname);
      const inline_control = grid_row?.columns?.[fieldname]?.field;
      experience_set_control_data(dialog_control || inline_control, options);
    });
  });
}
