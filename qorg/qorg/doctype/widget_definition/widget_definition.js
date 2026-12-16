frappe.ui.form.on('Widget Definition', {
    refresh(frm) {
        frm.set_intro(__("Widgets display permission-filtered records from approved providers. My Work Center supports My Assigned Work and Needs Attention. Select a placement and an approved provider; records open using their existing document routes."), 'blue');
        frm.trigger('explain_supported_widget');
        frm.trigger('load_metric_fields');
        frm.trigger('configure_advanced_fields');
    },
    explain_supported_widget(frm) {
        const examples = {
            my_work_assignments: __('My Assigned Work: displays permission-filtered ToDo assignments in My Work Center. Each item opens its existing document route.'),
            attention_center: __('Needs Attention: displays available attention items. Records without a valid route are not actionable.'),
            executive_metrics: __('Executive Metrics: uses the existing Executive Brief metrics provider.')
        };
        const key = frm.doc.widget_key || '';
        if (examples[key]) frm.set_intro(examples[key], 'blue');
    },
    configure_advanced_fields(frm) {
        const advanced = ['route_json',
            'surfaces','device_classes','languages','required_feature','allowed_roles',
            'states','metric_source_doctype',
            'metric_filter_field','metric_filter_operator','metric_filter_source','metric_filter_value'];
        const visible = Boolean(frm.__advanced_visible);
        advanced.forEach(field => frm.toggle_display(field, visible));
        if (frm.__advanced_button_label) frm.remove_custom_button(frm.__advanced_button_label);
        const label = visible ? __('Hide advanced settings') : __('Show advanced settings');
        frm.__advanced_button_label = label;
        frm.add_custom_button(label, () => {
            frm.__advanced_visible = !visible;
            frm.trigger('configure_advanced_fields');
        });
    },
    widget_key(frm) {
        if (frm.is_new() && frm.doc.widget_key && !frm.doc.label) {
            const suggested = frm.doc.widget_key.replace(/[_-]+/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
            frm.set_value('label', suggested);
        }
        frm.trigger('explain_supported_widget');
        frm.trigger('load_metric_fields');
    },
    load_metric_fields(frm) {
        if (frm.doc.widget_type !== 'Metric' || !frm.doc.widget_key) {
            frm.set_df_property('metric_filter_field', 'options', '\n');
            return;
        }
        const requestedKey = frm.doc.widget_key;
        frappe.call({method: 'qorg.qorg.experience.indicator_filters.get_metric_filter_fields',
            args: {widget_key: frm.doc.widget_key},
            callback(r) {
                const result = r.message || {};
                if (frm.doc.widget_key !== requestedKey || frm.doc.widget_type !== 'Metric'
                    || !result.doctype || !Array.isArray(result.fields)) return;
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
