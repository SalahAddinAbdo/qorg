frappe.ui.form.on("Document Journey", {
  setup(frm) {
    frm.set_query("reference_document_type", () => ({filters: {istable: 0, issingle: 0}}));
    frm.set_query("provider", () => ({filters: {enabled: 1}}));
    load_applicability_fields(frm);
  },
  refresh(frm) {
    frm.set_intro(__("Document journeys monitor progress and remind users about expected records. They do not restrict normal navigation or document creation."), "blue");
    configure_stage_controls(frm);
    configure_transition_controls(frm);
    frm.__journey_previous_root = frm.doc.reference_document_type;
    load_applicability_fields(frm);
    if (!frm.is_new()) {
      frm.add_custom_button(__("Validate Route"), () => validate_route(frm), __("Journey"));
      frm.add_custom_button(__("Preview Route"), () => preview_route(frm), __("Journey"));
      if (frm.doc.definition_source !== "Built-in" || frm.doc.allow_customer_override) {
        frm.add_custom_button(__("Create New Route from This"), () => duplicate_route(frm), __("Journey"));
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
  reference_document_type(frm) {
    const current = frm.doc.reference_document_type;
    const previous = frm.__journey_previous_root;
    if (frm.__journey_resetting_root) return;
    if (!previous || previous === current) {
      frm.__journey_previous_root = current;
      load_applicability_fields(frm);
      return;
    }
    const reset = () => {
      ["stages", "transitions", "applicability_rules"].forEach(field => frm.clear_table(field));
      frm.set_value("provider", "");
      frm.set_value("is_default", 0);
      frm.__journey_previous_root = current;
      frm.refresh_fields();
      load_applicability_fields(frm);
    };
    if (frm.doc.stages?.length || frm.doc.transitions?.length || frm.doc.applicability_rules?.length) {
      frappe.confirm(__("Changing the starting document will clear stages, connections and conditions. Continue?"), reset, () => {
        frm.__journey_resetting_root = true;
        frm.set_value("reference_document_type", previous).then(() => {
          frm.__journey_resetting_root = false;
          load_applicability_fields(frm);
        });
      });
    } else reset();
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
    const esc = frappe.utils.escape_html;
    const stages = r.message?.stages || [];
    const labels = Object.fromEntries(stages.map(row => [row.key,row.label]));
    const rows=stages.map(x=>`<li><strong>${esc(x.label)}</strong> <span class="text-muted">${esc(x.document_type)} · ${esc(__(x.required?"Required":"Optional"))} · ${esc(__(x.completion_policy || ""))}</span>${x.condition ? `<div class="text-muted">${esc(x.condition)}</div>` : ""}</li>`).join("");
    const edges = (r.message?.transitions || []).map(edge => `<li>${esc(labels[edge.from_stage] || edge.from_stage)} → ${esc(labels[edge.to_stage] || edge.to_stage)} · ${esc(__(edge.type))}${edge.condition ? ` <code>${esc(edge.condition)}</code>` : ""}</li>`).join("");
    frappe.msgprint({title:__("Route Preview"),message:`<p>${__("Guidance only. This route does not block navigation.")}</p><ol>${rows}</ol><p><strong>${__("Transitions")}</strong> · ${esc(__(r.message?.reconnect_policy || ""))}</p><ul>${edges}</ul>`});
  });
}
function duplicate_route(frm) {
  frappe.call({method:"qorg.qorg.doctype.document_journey.document_journey.duplicate_as_custom",args:{name:frm.doc.name},freeze:true}).then((r)=>{ if(r.message) frappe.set_route("Form","Document Journey",r.message); });
}

// One native Frappe control per field. No mutation of shared Grid DocFields,
// no polling, no duplicate input overlays, and no extra persistent fields.
const JOURNEY_FIELD_TYPES = new Set(["Data", "Select", "Link", "Check", "Int", "Float", "Currency", "Percent", "Date", "Datetime"]);
const JOURNEY_ORDER_TYPES = new Set(["Int", "Float", "Currency", "Percent", "Date", "Datetime"]);
const JOURNEY_NO_VALUE = new Set(["Is Set", "Is Not Set"]);
const journey_field_cache = new Map();

function journey_fields(doctype) {
  const meta = frappe.get_meta(doctype);
  const fields = (meta?.fields || []).filter(df => df.fieldname && JOURNEY_FIELD_TYPES.has(df.fieldtype) && !["owner", "modified_by"].includes(df.fieldname));
  if (doctype === "Material Request") {
    fields.push({fieldname:"items.item_code",label:__("Item Code (Any Row)"),fieldtype:"Link",options:"Item"});
    fields.push({fieldname:"items.is_fixed_asset",label:__("Fixed Asset Item (Any Row)"),fieldtype:"Check"});
  }
  return fields;
}

function load_applicability_fields(frm) {
  const doctype = frm.doc.reference_document_type;
  const grid = frm.fields_dict.applicability_rules?.grid;
  if (!doctype || !grid) return;
  frappe.model.with_doctype(doctype, () => {
    if (frm.doc.reference_document_type !== doctype) return;
    const fields = journey_fields(doctype);
    journey_field_cache.set(doctype, fields);
    // Select is a native Frappe field; updating grid metadata before the
    // row opens is reliable even when metadata was loaded asynchronously.
    const choices = fields.map(df => ({
      value: df.fieldname,
      label: __(df.label || df.fieldname),
      description: `${df.fieldtype} · ${df.fieldname}`,
    }));
    grid.get_field("source_field").df.fieldtype = "Autocomplete";
    for (const grid_row of grid.grid_rows || []) {
      const control = grid_row?.get_field?.("source_field") || grid_row?.columns?.source_field?.field;
      if (typeof control?.set_data === "function") control.set_data(choices);
    }
    for (const grid_row of grid.grid_rows || []) {
      if (grid_row.grid_form?.fields_dict?.source_field) {
        const control = grid_row.grid_form.fields_dict.source_field;
        if (typeof control.set_data === "function") control.set_data(choices);
      }
    }
  });
}

frappe.ui.form.on("Journey Applicability Rule", {
  form_render(frm, cdt, cdn) {
    load_applicability_fields(frm);
    render_applicability_value(frm, cdt, cdn);
  },
  source_field(frm, cdt, cdn) {
    frappe.model.set_value(cdt, cdn, "expected_value", "");
    frappe.model.set_value(cdt, cdn, "operator", "Equals");
    window.setTimeout(() => render_applicability_value(frm, cdt, cdn), 0);
  },
  operator(frm, cdt, cdn) {
    frappe.model.set_value(cdt, cdn, "expected_value", "");
    window.setTimeout(() => render_applicability_value(frm, cdt, cdn), 0);
  },
});

function render_applicability_value(frm, cdt, cdn) {
  const doctype = frm.doc.reference_document_type;
  const row = locals[cdt]?.[cdn];
  const grid = frm.fields_dict.applicability_rules?.grid;
  const grid_row = grid?.grid_rows_by_docname?.[cdn];
  if (!doctype || !row || !grid_row?.grid_form) return;
  frappe.model.with_doctype(doctype, () => {
    if (frm.doc.reference_document_type !== doctype || !locals[cdt]?.[cdn]) return;
    const controls = grid_row.grid_form?.fields_dict || {};
    const getControl = (name) => grid_row.get_field?.(name) || controls[name] || grid_row.columns?.[name]?.field;
    const fields = journey_field_cache.get(doctype) || journey_fields(doctype);
    const field = fields.find(df => df.fieldname === row.source_field);
    const source = getControl("source_field");
    if (source) {
      const choices = fields.map(df => ({
        value: df.fieldname,
        label: __(df.label || df.fieldname),
        description: `${df.fieldtype} · ${df.fieldname}`,
      }));
      if (typeof source.set_data === "function") source.set_data(choices);
    }
    const operator = getControl("operator");
    if (operator) {
      const options = ["Equals", "Not Equals", "In", "Not In", "Is Set", "Is Not Set"];
      if (field && JOURNEY_ORDER_TYPES.has(field.fieldtype)) options.push("Greater Than", "Greater Than or Equal", "Less Than", "Less Than or Equal");
      operator.df.options = options.join("\n");
      operator.refresh();
    }
    const base = getControl("expected_value");
    if (!base?.$wrapper?.length) return;
    base.$wrapper.find(".qorg-journey-native-value").remove();
    const original = base.$wrapper.find(".control-input, .control-value").filter(function () {
      return !$(this).closest(".qorg-journey-native-value").length;
    });
    original.show();
    if (!field || JOURNEY_NO_VALUE.has(row.operator)) return;
    const multiple = ["In", "Not In"].includes(row.operator);
    const fieldtype = multiple && ["Select", "Link"].includes(field.fieldtype) ? "MultiSelectList" : multiple ? "Data" : field.fieldtype;
    const options = field.fieldtype === "Check" && !multiple ? "" : field.options || "";
    const mount = $('<div class="qorg-journey-native-value"></div>').appendTo(base.$wrapper);
    const values = (row.expected_value || "").split(",").filter(Boolean);
    const get_data = fieldtype === "MultiSelectList" ? (text) => field.fieldtype === "Link"
      ? frappe.db.get_link_options(field.options, text)
      : Promise.resolve((field.options || "").split("\n").filter(x => x && x.toLowerCase().includes((text || "").toLowerCase())).map(value => ({value, description:value}))) : undefined;
    let control;
    const df = {
      fieldname:"journey_rule_value", label:__(field.label || "Expected Value"),
      fieldtype, options, get_data, default:fieldtype === "MultiSelectList" ? values : row.expected_value || "",
      onchange: () => {
        if (!control || !locals[cdt]?.[cdn]) return;
        const value = control.get_value();
        const stored = Array.isArray(value) ? value.join(",") : String(value ?? "");
        if (stored !== String(locals[cdt][cdn].expected_value ?? "")) {
          frappe.model.set_value(cdt, cdn, "expected_value", stored);
        }
      },
    };
    control = frappe.ui.form.make_control({parent:mount, df, render_input:true});
    control.refresh();
    // Hide only the original input. A descendant selector would also hide
    // the newly generated Select/Link control inside the dynamic mount.
    original.hide();
    mount.show();
    control.$input?.attr("aria-label", __(field.label || "Expected Value"));
  });
}
