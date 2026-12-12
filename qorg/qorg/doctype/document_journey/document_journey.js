frappe.ui.form.on("Document Journey", {
  setup(frm) {
    frm.set_query("reference_document_type", () => ({filters: {istable: 0, issingle: 0}}));
    frm.set_query("provider", () => ({filters: {enabled: 1}}));
    frm.fields_dict.applicability_rules?.grid?.get_field("source_field")?.set_data?.([]);
  },
  refresh(frm) {
    frm.set_intro(__("Document journeys monitor progress and remind users about expected records. They do not restrict normal navigation or document creation."), "blue");
    configure_stage_controls(frm);
    configure_transition_controls(frm);
    if (!frm.is_new()) {
      frm.add_custom_button(__("Validate Route"), () => validate_route(frm), __("Journey"));
      frm.add_custom_button(__("Preview Route"), () => preview_route(frm), __("Journey"));
      if (frm.doc.definition_source === "Built-in" && frm.doc.allow_customer_override) {
        frm.add_custom_button(__("Duplicate as Custom Route"), () => duplicate_route(frm), __("Journey"));
      }
    }
    const locked = frm.doc.definition_source === "Built-in";
    ["label", "reference_document_type", "journey_type", "company", "is_default", "description", "stages", "auto_build_transitions", "transitions", "priority", "provider", "reconnect_policy", "applicability_mode", "applicability_rules"].forEach((f) => frm.set_df_property(f, "read_only", locked ? 1 : 0));
  },
  validate(frm) {
    // Frappe checks required fields on the client before Python
    // before_validate can generate the technical keys.
    prepare_journey_keys(frm);
  },
  label(frm) {
    if (frm.is_new() && !frm.doc.journey_key) prepare_journey_keys(frm);
  },
  stages_on_form_rendered(frm) { configure_stage_controls(frm); },
  transitions_on_form_rendered(frm) { configure_transition_controls(frm); },
});

function journey_slug(value) {
  return String(value || "").trim().toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "") || "journey";
}

function prepare_journey_keys(frm) {
  if (!frm.doc.journey_key && frm.doc.label) {
    // Server _available_key() remains responsible for collision resolution.
    frm.doc.journey_key = journey_slug(frm.doc.label);
  }
  const used = new Set();
  const counters = {};
  (frm.doc.stages || []).forEach((row, index) => {
    const doctype = row.document_type || "stage";
    counters[doctype] = (counters[doctype] || 0) + 1;
    let key = journey_slug(row.stage_key || doctype || row.label);
    if (used.has(key)) {
      const base = key;
      let suffix = counters[doctype];
      key = `${base}_${suffix}`;
      while (used.has(key)) key = `${base}_${++suffix}`;
    }
    row.stage_key = key;
    row.sequence = (index + 1) * 10;
    used.add(key);
  });
  frm.refresh_field("journey_key");
  frm.refresh_field("stages");
}

frappe.ui.form.on("Journey Stage", {
  document_type(frm, cdt, cdn) {
    const row = locals[cdt][cdn];
    if (!row.document_type) return;
    if (!row.label) frappe.model.set_value(cdt, cdn, "label", row.document_type);
    frappe.model.with_doctype(row.document_type, () => {
      const meta = frappe.get_meta(row.document_type);
      frappe.model.set_value(cdt, cdn, "completion_policy", meta.is_submittable ? "Submitted Document" : "Saved Document");
    });
  },
  stages_add(frm, cdt, cdn) { renumber_stages(frm); },
  stages_remove(frm) { renumber_stages(frm); },
  form_render(frm) { configure_stage_controls(frm); },
});

frappe.ui.form.on("Journey Transition", {
  form_render(frm) { configure_transition_controls(frm); },
});

function stage_options(frm) {
  return (frm.doc.stages || []).filter((r) => r.stage_key).map((r) => ({value: r.stage_key, label: r.label || r.document_type, description: r.document_type}));
}
function set_data(control, data) {
  if (!control) return;
  if (control.set_data) control.set_data(data);
  else { control.df.options = data; control.refresh?.(); }
}
function configure_stage_controls(frm) {
  const grid = frm.fields_dict.stages?.grid;
  if (!grid) return;
  grid.get_field("document_type").get_query = () => ({filters: {istable: 0, issingle: 0}});
  const groups = [...new Set((frm.doc.stages || []).map((r) => r.parallel_group).filter(Boolean))].map((x) => ({value:x,label:x}));
  Object.values(grid.grid_rows_by_docname || {}).forEach((row) => set_data(row.get_field?.("parallel_group"), groups));
}
function configure_transition_controls(frm) {
  const grid = frm.fields_dict.transitions?.grid;
  if (!grid) return;
  const options = stage_options(frm);
  const groups = [...new Set((frm.doc.stages || []).map((r) => r.parallel_group).filter(Boolean))].map((x) => ({value:x,label:x}));
  Object.values(grid.grid_rows_by_docname || {}).forEach((row) => {
    set_data(row.get_field?.("from_stage"), options);
    set_data(row.get_field?.("to_stage"), options);
    set_data(row.get_field?.("parallel_group"), groups);
  });
}
function renumber_stages(frm) {
  (frm.doc.stages || []).forEach((row, i) => { row.sequence = (i + 1) * 10; });
  frm.refresh_field("stages");
}
function validate_route(frm) {
  frappe.call({method:"qorg.qorg.doctype.document_journey.document_journey.validate_route", args:{name:frm.doc.name}, freeze:true}).then((r) => {
    const m=r.message||{}; frappe.msgprint({title: m.valid ? __("Route is valid") : __("Route needs attention"), indicator:m.valid?"green":"orange", message:(m.messages||[]).map((x)=>`<div>${frappe.utils.escape_html(x)}</div>`).join("") || __("No configuration issues were found.")});
  });
}
function preview_route(frm) {
  frappe.call({method:"qorg.qorg.doctype.document_journey.document_journey.preview_route", args:{name:frm.doc.name}}).then((r) => {
    const rows=(r.message?.stages||[]).map((x)=>`<li><strong>${frappe.utils.escape_html(x.label)}</strong> <span class="text-muted">${frappe.utils.escape_html(x.document_type)}</span></li>`).join("");
    frappe.msgprint({title:__("Route Preview"),message:`<p>${__("Guidance only. This route does not block navigation.")}</p><ol>${rows}</ol>`});
  });
}
function duplicate_route(frm) {
  frappe.call({method:"qorg.qorg.doctype.document_journey.document_journey.duplicate_as_custom",args:{name:frm.doc.name},freeze:true}).then((r)=>{ if(r.message) frappe.set_route("Form","Document Journey",r.message); });
}

// Route applicability: choose existing fields and type-appropriate values.
frappe.ui.form.on("Journey Applicability Rule", {
  form_render(frm, cdt, cdn) { configure_applicability_row(frm, cdt, cdn); },
  source_field(frm, cdt, cdn) {
    frappe.model.set_value(cdt, cdn, "expected_value", "");
    configure_applicability_row(frm, cdt, cdn);
  },
  operator(frm, cdt, cdn) {
    frappe.model.set_value(cdt, cdn, "expected_value", "");
    configure_applicability_row(frm, cdt, cdn);
  },
});

function configure_applicability_row(frm, cdt, cdn) {
  const doctype = frm.doc.reference_document_type;
  const row = locals[cdt]?.[cdn];
  const grid_row = frm.fields_dict.applicability_rules?.grid?.grid_rows_by_docname?.[cdn];
  if (!doctype || !row || !grid_row) return;
  frappe.model.with_doctype(doctype, () => {
    const meta = frappe.get_meta(doctype);
    const allowed = new Set(["Data", "Select", "Link", "Check", "Int", "Float", "Currency", "Percent", "Date", "Datetime"]);
    const fields = (meta.fields || []).filter(df => allowed.has(df.fieldtype) && df.fieldname && !["owner", "modified_by"].includes(df.fieldname));
    if (doctype === "Material Request") {
      fields.push({fieldname:"items.item_code",label:__("Item Code (Any Row)"),fieldtype:"Link",options:"Item"});
      fields.push({fieldname:"items.is_fixed_asset",label:__("Fixed Asset Item (Any Row)"),fieldtype:"Check"});
    }
    grid_row.get_field?.("source_field")?.set_data?.(fields.map(df => ({value:df.fieldname,label:__(df.label || df.fieldname),description:df.fieldtype})));
    const field = fields.find(df => df.fieldname === row.source_field);
    const operatorControl = grid_row.get_field?.("operator");
    if (operatorControl && field) {
      const operators = ["Equals", "Not Equals", "In", "Not In", "Is Set", "Is Not Set"];
      if (["Int", "Float", "Currency", "Percent", "Date", "Datetime"].includes(field.fieldtype)) {
        operators.push("Greater Than", "Greater Than or Equal", "Less Than", "Less Than or Equal");
      }
      operatorControl.df.options = operators.join("\n");
      operatorControl.refresh?.();
    }
    const base = grid_row.get_field?.("expected_value");
    if (!base?.$wrapper?.length) return;
    base.$wrapper.find(".qorg-journey-value-control").remove();
    base.$wrapper.find(".control-input, .control-value").show();
    if (!field || ["Is Set", "Is Not Set"].includes(row.operator)) return;
    // Reuse the exact dynamic-control pattern used by desktop metric filters.
    const multiple = ["In", "Not In"].includes(row.operator);
    const fieldtype = multiple && ["Select", "Link"].includes(field.fieldtype) ? "MultiSelectList" : multiple ? "Data" : field.fieldtype;
    const get_data = fieldtype === "MultiSelectList" ? (txt) => field.fieldtype === "Link"
      ? frappe.db.get_link_options(field.options, txt)
      : Promise.resolve((field.options || "").split("\n").filter(x => x.toLowerCase().includes((txt || "").toLowerCase())).map(x => ({value:x,description:x}))) : undefined;
    const mount = $('<div class="qorg-journey-value-control"></div>').appendTo(base.$wrapper);
    base.$wrapper.find(".control-input, .control-value").not(mount).hide();
    let control;
    control = frappe.ui.form.make_control({
      parent: mount,
      df: {fieldname:"journey_expected_value_dynamic",label:__(field.label || "Value"),fieldtype,
           options: field.options || "",default:row.expected_value ?? "",get_data,
           onchange: () => {
             const value = control.get_value();
             frappe.model.set_value(cdt, cdn, "expected_value", Array.isArray(value) ? value.join(",") : value);
           }},
      render_input: true,
    });
    control.refresh();
    control.set_value(fieldtype === "MultiSelectList" ? (row.expected_value || "").split(",").filter(Boolean) : row.expected_value ?? "");
    control.$input?.attr("aria-label", __(field.label || "Value"));
  });
}
