frappe.ui.form.on('Widget Definition', {
    refresh(frm) { frm.trigger('load_metric_fields'); },
    widget_key(frm) { frm.trigger('load_metric_fields'); },
    load_metric_fields(frm) {
        if (frm.doc.widget_type !== 'Metric' || !frm.doc.widget_key) return;
        const requestedKey = frm.doc.widget_key;
        frappe.call({method: 'qorg.qorg.experience.indicator_filters.get_metric_filter_fields',
            args: {widget_key: frm.doc.widget_key},
            callback(r) {
                const result = r.message || {};
                if (frm.doc.widget_key !== requestedKey) return;
                frm.set_df_property('metric_filter_field', 'options',
                    [''].concat((result.fields || []).map(f => f.value)).join('\n'));
                if (result.doctype && frm.doc.metric_source_doctype !== result.doctype)
                    frm.set_value('metric_source_doctype', result.doctype);
                if (frm.doc.metric_filter_field && !(result.fields || []).some(f => f.value === frm.doc.metric_filter_field))
                    frm.set_value('metric_filter_field', '');
            }});
    },
    metric_filter_field(frm) {
        if (!frm.doc.metric_filter_field) return;
        // The backend is authoritative; the UI keeps the operator conservative.
        if (!frm.doc.metric_filter_operator) frm.set_value('metric_filter_operator', '=');
    }
});
