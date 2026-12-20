(() => {
  "use strict";

  const VALUE_TYPES = new Set(["Select", "Link", "Dynamic Link", "Check", "Date", "Datetime", "Time", "Int", "Float", "Currency", "Percent", "Duration", "Data"]);
  const NO_VALUE_OPERATORS = new Set(["Is Set", "Is Not Set"]);

  function field_df(doctype, fieldname) {
    if (!doctype || !fieldname) return null;
    if (fieldname === "name") return {fieldname: "name", label: __("ID"), fieldtype: "Data"};
    return frappe.get_meta(doctype)?.fields?.find((df) => df.fieldname === fieldname) || null;
  }

  function dynamic_df(source, value_field, row, on_change) {
    const fieldtype = VALUE_TYPES.has(source?.fieldtype) ? source.fieldtype : "Data";
    const df = {
      fieldname: `${value_field}__dynamic`,
      label: __(source?.label || "Value"),
      fieldtype,
      options: source?.options || "",
      default: row[value_field] ?? "",
      reqd: 0,
      only_select: source?.only_select,
      ignore_user_permissions: source?.ignore_user_permissions,
      onchange: on_change,
    };
    if (fieldtype === "Dynamic Link") {
      const target = row[source.options];
      df.fieldtype = target ? "Link" : "Data";
      df.options = target || "";
    }
    return df;
  }

  function original_control(grid_row, fieldname) {
    return grid_row?.get_field?.(fieldname) || grid_row?.columns?.[fieldname]?.field || null;
  }

  function render(frm, table_field, cdt, cdn, index) {
    const row = locals[cdt]?.[cdn];
    const grid_row = frm.fields_dict[table_field]?.grid?.grid_rows_by_docname?.[cdn];
    if (!row || !grid_row) return;

    const field_field = `filter_${index}_field`;
    const operator_field = `filter_${index}_operator`;
    const value_field = `filter_${index}_value`;
    const base = original_control(grid_row, value_field);
    if (!base?.$wrapper?.length) return;

    base.$wrapper.find(".qorg-dynamic-filter-value").remove();
    base.$wrapper.find(".control-input, .control-value").show();

    if (!row[field_field] || NO_VALUE_OPERATORS.has(row[operator_field])) return;
    const source = field_df(row.doctype_name, row[field_field]);
    if (!source) return;

    const mount = $('<div class="qorg-dynamic-filter-value"></div>').appendTo(base.$wrapper);
    base.$wrapper.find(".control-input, .control-value").not(mount).hide();

    let dynamic;
    const sync = () => frappe.model.set_value(cdt, cdn, value_field, dynamic.get_value());
    dynamic = frappe.ui.form.make_control({
      parent: mount,
      df: dynamic_df(source, value_field, row, sync),
      render_input: true,
    });
    dynamic.refresh();
    dynamic.set_value(row[value_field] ?? "");
    dynamic.$input?.attr("aria-label", __(source.label || "Value"));
    base.__qorg_dynamic_control = dynamic;
  }

  function refresh(frm, table_field, cdt, cdn) {
    const row = locals[cdt]?.[cdn];
    if (!row?.doctype_name) return;
    frappe.model.with_doctype(row.doctype_name, () => {
      render(frm, table_field, cdt, cdn, 1);
      render(frm, table_field, cdt, cdn, 2);
    });
  }

  function field_changed(frm, table_field, cdt, cdn, index) {
    const row = locals[cdt]?.[cdn];
    if (!row) return;
    const field = row[`filter_${index}_field`];
    frappe.model.set_value(cdt, cdn, `filter_${index}_value`, "");
    if (field && !row[`filter_${index}_operator`]) {
      frappe.model.set_value(cdt, cdn, `filter_${index}_operator`, "Equals");
    }
    window.setTimeout(() => refresh(frm, table_field, cdt, cdn), 0);
  }

  // Widget Definition reuses the same metadata-driven Frappe controls as page metric filters.
  function widget_refresh(frm, cdt, cdn) {
    const row = locals[cdt]?.[cdn];
    const doctype = frm.doc.metric_source_doctype;
    if (!row || !doctype || !frm.fields_dict.source_filters?.grid) return;
    frappe.model.with_doctype(doctype, () => {
      const grid_row = frm.fields_dict.source_filters.grid.grid_rows_by_docname?.[cdn];
      const base = original_control(grid_row, 'value');
      if (!base?.$wrapper?.length) return;
      base.$wrapper.find('.qorg-dynamic-filter-value').remove();
      base.$wrapper.find('.control-input, .control-value').show();
      if (row.value_source !== 'Fixed Value' || NO_VALUE_OPERATORS.has(row.operator)) {
        base.$wrapper.find('.control-input, .control-value').hide();
        return;
      }
      if (!row.fieldname) return;
      const source = field_df(doctype, row.fieldname);
      if (!source) return;
      const mount = $('<div class="qorg-dynamic-filter-value"></div>').appendTo(base.$wrapper);
      base.$wrapper.find('.control-input, .control-value').not(mount).hide();
      let control;
      const sync = () => frappe.model.set_value(cdt, cdn, 'value', control.get_value());
      control = frappe.ui.form.make_control({
        parent: mount, df: dynamic_df(source, 'value', row, sync), render_input: true
      });
      control.refresh();
      control.set_value(row.value ?? '');
      control.$input?.attr('aria-label', __(source.label || 'Value'));
      base.__qorg_dynamic_control = control;
    });
  }
  function widget_field_changed(frm, cdt, cdn) {
    frappe.model.set_value(cdt, cdn, 'value', '');
    window.setTimeout(() => widget_refresh(frm, cdt, cdn), 0);
  }
  window.qorg_dynamic_filter_value = {refresh, field_changed, widget_refresh, widget_field_changed};
})();
