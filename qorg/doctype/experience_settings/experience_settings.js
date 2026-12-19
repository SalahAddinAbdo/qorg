/* Experience Settings: bind the proven Workspace Presentation Metric editor to each page metrics grid. */
frappe.ui.form.on("Experience Settings", {
  refresh(frm) {
    ["executive_page_metrics", "my_work_page_metrics", "preview_page_metrics"].forEach(table => {
      frm.set_query("widget_definition", table, () => ({
        filters: { enabled: 1, widget_type: ["in", ["Metric", "Chart", "Table", "List"]] }
      }));
    });
  }
});

frappe.ui.form.on("Workspace Presentation Metric", {
  async widget_definition(frm, cdt, cdn) {
    const row = locals[cdt]?.[cdn];
    if (!row || !row.widget_definition || row.parenttype !== "Experience Settings") return;
    const selected = row.widget_definition;
    try {
      const result = await frappe.db.get_value("Widget Definition", selected,
        ["widget_type", "enabled", "metric_source_doctype", "data_source_type", "data_report"]);
      if (locals[cdt]?.[cdn]?.widget_definition !== selected) return;
      const definition = result?.message || {};
      if (!definition.enabled || !["Metric", "Chart", "Table", "List"].includes(definition.widget_type) || (definition.data_source_type === "DocType" && !definition.metric_source_doctype) || (definition.data_source_type === "Report" && !definition.data_report)) {
        frappe.msgprint(__("Select an enabled Metric, Chart, Table, or List Widget Definition with a valid source."));
        await frappe.model.set_value(cdt, cdn, "widget_definition", "");
        return;
      }
      if (definition.metric_source_doctype && row.doctype_name !== definition.metric_source_doctype) {
        await frappe.model.set_value(cdt, cdn, "doctype_name", definition.metric_source_doctype);
      }
    } catch (error) {
      frappe.msgprint(__("The selected Widget Definition could not be loaded."));
    }
  },
  doctype_name(frm, cdt, cdn) {
    frappe.model.set_value(cdt, cdn, "filter_1_field", "");
    frappe.model.set_value(cdt, cdn, "filter_2_field", "");
    experience_set_filter_options(frm, cdt, cdn);
    experience_set_sum_options(frm, cdt, cdn);
    qorg_dynamic_filter_value.refresh(frm, locals[cdt][cdn].parentfield, cdt, cdn);
  },
  direct_aggregate(frm, cdt, cdn) {
    experience_set_sum_options(frm, cdt, cdn);
  },
  form_render(frm, cdt, cdn) {
    experience_set_filter_options(frm, cdt, cdn);
    experience_set_sum_options(frm, cdt, cdn);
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

function experience_set_sum_options(frm, cdt, cdn) {
  const row = locals[cdt]?.[cdn];
  if (!row || row.parenttype !== 'Experience Settings' || !row.doctype_name) return;
  frappe.model.with_doctype(row.doctype_name, () => {
    const meta = frappe.get_meta(row.doctype_name);
    const numeric = new Set(['Int', 'Float', 'Currency', 'Percent']);
    const options = (meta.fields || []).filter(df => df.fieldname && numeric.has(df.fieldtype))
      .map(df => ({value: df.fieldname, label: __(df.label || df.fieldname), description: df.fieldtype}));
    const gridRow = frm.fields_dict[row.parentfield]?.grid?.grid_rows_by_docname?.[cdn];
    experience_set_control_data(gridRow?.get_field?.('direct_value_field') ||
      gridRow?.columns?.direct_value_field?.field, options);
  });
}

// Normalize only source-specific values when the user explicitly changes source.
// Never alter the independent Page Break After This Row customization.
frappe.ui.form.on('Workspace Presentation Metric', {
  registered_indicator(frm, cdt, cdn) {
    const row = locals[cdt]?.[cdn];
    if (!row || !row.registered_indicator) return;
    ['doctype_name','widget_definition','direct_value_field'].forEach(k => frappe.model.set_value(cdt, cdn, k, ''));
    frappe.model.set_value(cdt, cdn, 'direct_aggregate', 'Count');
  },
  widget_definition(frm, cdt, cdn) {
    const row = locals[cdt]?.[cdn];
    if (!row || !row.widget_definition) return;
    ['registered_indicator','direct_value_field'].forEach(k => frappe.model.set_value(cdt, cdn, k, ''));
    frappe.model.set_value(cdt, cdn, 'direct_aggregate', 'Count');
  },
  doctype_name(frm, cdt, cdn) {
    const row = locals[cdt]?.[cdn];
    if (!row || !row.doctype_name || row.widget_definition) return;
    frappe.model.set_value(cdt, cdn, 'registered_indicator', '');
    frappe.model.set_value(cdt, cdn, 'direct_value_field', '');
  }
});
