
// Widget row defaults are advisory; permission and provider checks remain server-side.
frappe.ui.form.on('Experience Profile', {
    setup(frm) {
        frm.set_query('widget', 'widgets', () => ({filters: {enabled: 1}}));
    }
});
frappe.ui.form.on('Widget Profile Row', {
    widget(frm, cdt, cdn) {
        const row = locals[cdt] && locals[cdt][cdn];
        if (!row || !row.widget) return;
        frappe.db.get_value('Widget Definition', row.widget, ['placement', 'refresh_policy'])
            .then(result => {
                if (!frm.doc.widgets || !frm.doc.widgets.some(item => item.name === cdn)) return;
                const values = result && result.message || {};
                if (!row.placement && values.placement) frappe.model.set_value(cdt, cdn, 'placement', values.placement);
                if (!row.refresh_policy && values.refresh_policy) frappe.model.set_value(cdt, cdn, 'refresh_policy', values.refresh_policy);
            });
    }
});
