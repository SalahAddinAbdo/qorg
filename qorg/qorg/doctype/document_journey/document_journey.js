frappe.ui.form.on("Document Journey", {
  setup(frm) {
    frm.set_query("reference_document_type", () => ({filters: {istable: 0, issingle: 0}}));
    frm.set_query("provider", () => ({filters: {enabled: 1}}));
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
    ["label", "reference_document_type", "journey_type", "company", "is_default", "description", "stages", "auto_build_transitions", "transitions", "priority", "provider", "reconnect_policy"].forEach((f) => frm.set_df_property(f, "read_only", locked ? 1 : 0));
  },
  stages_on_form_rendered(frm) { configure_stage_controls(frm); },
  transitions_on_form_rendered(frm) { configure_transition_controls(frm); },
});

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
