frappe.ui.form.on("Q Org Design System Settings", {
    refresh(frm) {
        frm.set_intro(__("Global colors, shape and typography apply to Desk and web. Login settings only control the login layout and slides."), "blue");
        configure_open_item_queries(frm);
    },

    font_source(frm) {
        if (frm.doc.font_source === "Google Fonts" && !frm.doc.font_stylesheet_url) {
            frappe.show_alert({message: __("Add the official Google Fonts CSS2 URL and only the weights you need."), indicator: "blue"});
        }
    },

    after_save() {
        localStorage.removeItem("qorg-ui-tokens-v1.2");
        localStorage.removeItem("qorg-ui-tokens-v1.2.1");
        localStorage.removeItem("qorg-theme-runtime-v1.3");
        sessionStorage.removeItem("qorg.desktop.home.v243");
        sessionStorage.removeItem("qorg.desktop.home.v244");
        sessionStorage.removeItem("qorg.desktop.home.v249");
        frappe.show_alert({message: __("Design settings saved. Reloading the interface to apply all values."), indicator: "green"});
        window.setTimeout(() => window.location.reload(), 250);
    },
});

frappe.ui.form.on("Q Org Open Item", {
    resource_type(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        const keep = {Page: "page", Report: "report", DocType: "reference_doctype"}[row.resource_type];
        ["page", "report", "reference_doctype"].forEach((fieldname) => {
            if (fieldname !== keep) frappe.model.set_value(cdt, cdn, fieldname, null);
        });
        frm.refresh_field("open_items");
    },
});

function configure_open_item_queries(frm) {
    const grid = frm.fields_dict.open_items?.grid;
    if (!grid) return;

    grid.get_field("report").get_query = () => ({filters: {disabled: 0}});
    grid.get_field("reference_doctype").get_query = () => ({filters: {istable: 0}});
}

frappe.ui.form.on("Q Org Desktop Shortcut", {
    action_type(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        const keep = {
            "New Document": "reference_doctype",
            "Open List": "reference_doctype",
            "Open Page": "page",
            "Open Report": "report",
            "Open Workspace": "workspace",
        }[row.action_type];
        ["reference_doctype", "page", "report", "workspace"].forEach((fieldname) => {
            if (fieldname !== keep) frappe.model.set_value(cdt, cdn, fieldname, null);
        });
        frm.refresh_field("desktop_home_shortcuts");
    },
});

frappe.ui.form.on("Q Org Design System Settings", {
    refresh(frm) {
        const shortcut_grid = frm.fields_dict.desktop_home_shortcuts?.grid;
        if (shortcut_grid) {
            shortcut_grid.get_field("reference_doctype").get_query = () => ({filters: {istable: 0}});
            shortcut_grid.get_field("report").get_query = () => ({filters: {disabled: 0}});
        }
        configure_desktop_metric_grid(frm);
    },
});


function configure_desktop_metric_grid(frm) {
    const grid = frm.fields_dict.desktop_home_metrics?.grid;
    if (!grid) return;
    grid.get_field("doctype_name").get_query = () => ({filters: {istable: 0}});
    grid.get_field("report").get_query = () => ({filters: {disabled: 0}});
}

function desktop_metric_filterable_fields(doctype_name) {
    const meta = frappe.get_meta(doctype_name);
    const excluded = new Set(["Section Break", "Column Break", "Tab Break", "HTML", "Button", "Table", "Table MultiSelect", "Image", "Fold", "Heading"]);
    return [{value: "name", label: __("ID"), description: __("Document ID")}].concat(
        (meta.fields || []).filter((df) => df.fieldname && !excluded.has(df.fieldtype) && !df.hidden)
            .map((df) => ({value: df.fieldname, label: __(df.label || df.fieldname), description: `${df.fieldtype} · ${df.fieldname}`}))
    );
}

function set_desktop_metric_filter_options(frm, cdt, cdn) {
    const row = locals[cdt][cdn];
    if (!row?.doctype_name) return;
    frappe.model.with_doctype(row.doctype_name, () => {
        const options = desktop_metric_filterable_fields(row.doctype_name);
        const grid_row = frm.fields_dict.desktop_home_metrics?.grid?.grid_rows_by_docname?.[cdn];
        ["filter_1_field", "filter_2_field"].forEach((fieldname) => {
            const control = grid_row?.get_field?.(fieldname) || grid_row?.columns?.[fieldname]?.field;
            if (!control) return;
            if (typeof control.set_data === "function") control.set_data(options);
            else { control.df.options = options; control.refresh?.(); }
        });
    });
}

frappe.ui.form.on("Workspace Presentation Metric", {
    doctype_name(frm, cdt, cdn) {
        ["filter_1_field", "filter_1_value", "filter_2_field", "filter_2_value"].forEach((fieldname) => frappe.model.set_value(cdt, cdn, fieldname, ""));
        set_desktop_metric_filter_options(frm, cdt, cdn);
        qorg_dynamic_filter_value.refresh(frm, "desktop_home_metrics", cdt, cdn);
    },
    form_render(frm, cdt, cdn) {
        set_desktop_metric_filter_options(frm, cdt, cdn);
        qorg_dynamic_filter_value.refresh(frm, "desktop_home_metrics", cdt, cdn);
    },
    filter_1_field(frm, cdt, cdn) { qorg_dynamic_filter_value.field_changed(frm, "desktop_home_metrics", cdt, cdn, 1); },
    filter_1_operator(frm, cdt, cdn) { qorg_dynamic_filter_value.refresh(frm, "desktop_home_metrics", cdt, cdn); },
    filter_2_field(frm, cdt, cdn) { qorg_dynamic_filter_value.field_changed(frm, "desktop_home_metrics", cdt, cdn, 2); },
    filter_2_operator(frm, cdt, cdn) { qorg_dynamic_filter_value.refresh(frm, "desktop_home_metrics", cdt, cdn); },
});
