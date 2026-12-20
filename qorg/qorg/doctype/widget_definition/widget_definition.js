frappe.ui.form.on('Widget Definition', {
    refresh(frm) {
        frm.set_intro(__("Choose a data source and widget type, configure its fields, then link it from Experience Settings. Page rows control its title, icon, filters and placement."), 'blue');
        frm.trigger('explain_supported_widget');
        frm.trigger('configure_advanced_fields');
        frm.trigger('load_metric_fields');
        frm.trigger('load_source_fields');
        (frm.doc.source_filters || []).forEach(row => qorg_dynamic_filter_value.widget_refresh(frm, row.doctype, row.name));
        if (!frm.doc.widget_purpose) frm.add_custom_button(__('Choose Approved Widget'), () => frm.trigger('choose_approved_widget'));
        if (!frm.is_new()) frm.add_custom_button(__('Preview Widget'), () => frm.trigger('preview_widget'));
    },
    widget_purpose(frm) {
        const map = {'My Assigned Work':'my_work_assignments','Needs Attention':'attention_center','Executive Metrics':'executive_metrics'};
        if (frm.__setting_purpose || !map[frm.doc.widget_purpose]) return;
        if (!frm.is_new() && frm.doc.widget_key && frm.doc.widget_key !== map[frm.doc.widget_purpose]) {
            frappe.msgprint(__("Create a new Widget Definition to change its purpose."));
            return;
        }
        frm.trigger('choose_approved_widget');
    },
    choose_approved_widget(frm) {
        const choices = [
            {key: 'my_work_assignments', label: __('My Assigned Work'), placement: 'My Work Center', type: 'List',
                provider: 'qorg.qorg.experience.attention_providers.todo_provider', surface: 'my-work-center',
                description: __('Permission-filtered open ToDo assignments for the signed-in user.')},
            {key: 'attention_center', label: __('Needs Attention'), placement: 'Attention Center', type: 'Attention',
                provider: 'qorg.qorg.experience.attention.collect_attention', surface: 'my-work-center,executive-brief',
                description: __('Permission-filtered operational attention items.')},
            {key: 'executive_metrics', label: __('Executive Metrics'), placement: 'Executive Brief', type: 'Metric',
                provider: 'qorg.qorg.experience.executive_brief.build_executive_brief', surface: 'executive-brief',
                description: __('Executive metrics from the existing approved source.')}
        ];
        const dialog = new frappe.ui.Dialog({title: __('Choose Approved Widget'), fields: [
            {fieldname: 'purpose', label: __('Widget Purpose'), fieldtype: 'Select', reqd: 1,
             options: choices.map(x => x.key).join('\n')}
        ], primary_action_label: __('Use This Widget'), primary_action(values) {
            const selected = choices.find(x => x.key === values.purpose);
            if (!selected) return;
            if (!frm.is_new() && frm.doc.widget_key && frm.doc.widget_key !== selected.key) {
                frappe.msgprint(__("Create a new Widget Definition to select a different purpose."));
                return;
            }
            const fields = {widget_purpose: selected.label, widget_key: selected.key, label: frm.doc.label || selected.label,
                widget_type: selected.type, placement: selected.placement,
                provider_method: selected.provider, permission_mode: 'Current User',
                interaction: 'Route', refresh_policy: 'Every 5 Minutes',
                stale_after_seconds: 300, definition: selected.description, surfaces: selected.surface,
                display_style: 'List', item_limit: 5, show_empty_state: 1, show_item_count: 1, show_item_actions: 1};
            frm.__setting_purpose = true;
            Promise.all(Object.entries(fields).map(([key,value]) => Promise.resolve(frm.set_value(key,value))))
                .then(() => { frm.trigger('configure_advanced_fields'); dialog.hide(); })
                .finally(() => { frm.__setting_purpose = false; });
        }});
        dialog.show();
        const map = {'My Assigned Work':'my_work_assignments','Needs Attention':'attention_center','Executive Metrics':'executive_metrics'};
        if (map[frm.doc.widget_purpose]) dialog.set_value('purpose', map[frm.doc.widget_purpose]);
    },
    work_provider_key(frm) {
        if (!frm.doc.work_provider_key) return;
        const values = {data_source_type: 'Registered Provider', widget_type: 'List',
            provider_method: 'qorg.qorg.experience.attention.collect_attention',
            placement: 'My Work Center', permission_mode: 'Current User',
            interaction: 'Route', refresh_policy: 'On Load', stale_after_seconds: 900};
        Object.entries(values).forEach(([key, value]) => frm.set_value(key, value));
    },
    metric_source_doctype(frm) { frm.trigger('load_source_fields'); },
    load_source_fields(frm) {
        const doctype = frm.doc.metric_source_doctype;
        if (!doctype) return;
        frappe.model.with_doctype(doctype, () => {
            if (frm.doc.metric_source_doctype !== doctype) return;
            const meta = frappe.get_meta(doctype);
            const allowed = ['Data', 'Select', 'Link', 'Dynamic Link', 'Check', 'Int', 'Float',
                'Currency', 'Percent', 'Date', 'Datetime', 'Time', 'Small Text'];
            const names = ['name', 'owner', 'creation', 'modified', 'docstatus']
                .concat((meta.fields || []).filter(df => allowed.includes(df.fieldtype)).map(df => df.fieldname));
            const entries = [{label: __('Record ID') + ' (name)', value: 'name'},
                {label: __('Owner') + ' (owner)', value: 'owner'},
                {label: __('Created On') + ' (creation)', value: 'creation'},
                {label: __('Modified On') + ' (modified)', value: 'modified'},
                {label: __('Document Status') + ' (docstatus)', value: 'docstatus'}]
                .concat((meta.fields || []).filter(df => allowed.includes(df.fieldtype))
                    .map(df => ({label: __(df.label || df.fieldname) + ' (' + df.fieldname + ')', value: df.fieldname})));
            const columnGrid = frm.fields_dict.list_column_rows && frm.fields_dict.list_column_rows.grid;
            if (columnGrid) {
                const columnEntries = entries.filter(item => item.value === 'name' || item.value === 'owner' ||
                    item.value === 'creation' || item.value === 'modified' ||
                    (meta.fields || []).some(df => df.fieldname === item.value &&
                        ['Data','Select','Link','Check','Date','Datetime','Int','Float','Currency','Percent','Small Text','Read Only'].includes(df.fieldtype)));
                columnGrid.update_docfield_property('fieldname', 'options', columnEntries);
                columnGrid.refresh();
                (columnGrid.grid_rows || []).forEach(row => {
                    const control = row.on_grid_fields_dict && row.on_grid_fields_dict.fieldname;
                    if (control && typeof control.set_data === 'function') control.set_data(columnEntries);
                });
            }
            const grid = frm.fields_dict.source_filters && frm.fields_dict.source_filters.grid;
            if (grid) {
                const unique = [...new Map(entries.map(item => [item.value, item])).values()];
                grid.update_docfield_property('fieldname', 'options', unique);
                // Autocomplete uses the native searchable Frappe field control.
                grid.refresh();
                const active = grid.grid_rows || [];
                active.forEach(row => {
                    const control = row.on_grid_fields_dict && row.on_grid_fields_dict.fieldname;
                    if (control && typeof control.set_data === 'function') control.set_data(unique);
                });
            }
        });
    },
    data_source_type(frm) {
        // Built-in definitions are registered contracts, not generic data sources.
        const reserved = ['my_work_assignments', 'attention_center', 'executive_metrics'];
        if (reserved.includes(frm.doc.widget_key) && frm.doc.data_source_type && frm.doc.data_source_type !== 'Registered Provider') {
            frappe.msgprint(__('Built-in widgets use their registered provider. Create a new Widget Key for a custom data source.'));
            frm.set_value('data_source_type', 'Registered Provider');
            return;
        }
        frm.trigger('configure_advanced_fields');
        if (frm.doc.data_source_type === 'Multiple DocTypes') {
            frm.set_value('widget_type', 'Metric');
            frm.set_value('provider_method', 'qorg.qorg.experience.widget_multi_sources.get_multi_metric');
        }
        if (frm.doc.data_source_type === 'Report') {
            frm.set_value('widget_type', 'Metric');
            frm.set_value('provider_method', 'qorg.qorg.experience.widget_data_sources.get_report_metric');
        }
        if (frm.doc.data_source_type === 'DocType') {
            if (!['Metric', 'Chart', 'Table', 'List'].includes(frm.doc.widget_type)) frm.set_value('widget_type', 'Metric');
            frm.set_value('provider_method', 'qorg.qorg.experience.widget_data_sources.get_metric');
        }
    },
    widget_type(frm) {
        if (['Report', 'Multiple DocTypes'].includes(frm.doc.data_source_type)
            && frm.doc.widget_type !== 'Metric') {
            frappe.msgprint(__('This source currently supports Metric widgets only.'));
            frm.set_value('widget_type', 'Metric');
            return;
        }
        frm.trigger('configure_advanced_fields');
    },
    chart_palette(frm) { frm.trigger('configure_advanced_fields'); },
    data_aggregate(frm) { frm.trigger('configure_advanced_fields'); },
    preview_widget(frm) {
        if (!frm.doc.widget_key) { frappe.msgprint(__("Select a Widget Purpose first.")); return; }
        frappe.call({method: 'qorg.qorg.experience.widget_runtime.preview_widget',
            args: {widget_key: frm.doc.widget_key}, callback(r) {
                const data = r.message || {};
                const fields = [
                    [__('Status'), data.status], [__('Placement'), data.placement],
                    [__('Page'), data.surface], [__('Available Records'), data.count],
                    [__('Valid Record Routes'), data.valid_routes],
                    [__('Already in Main Panels'), data.duplicated_in_page],
                    [__('Explanation'), data.reason]
                ];
                const wrapper = $('<div class="widget-preview-details"></div>');
                fields.forEach(([label,value]) => {
                    if (value === undefined || value === null) return;
                    const row = $('<p></p>').appendTo(wrapper);
                    $('<strong></strong>').text(label + ': ').appendTo(row);
                    $('<span></span>').text(String(value)).appendTo(row);
                });
                frappe.msgprint({title: __('Widget Preview'), message: wrapper.html(), indicator: 'blue'});
            }});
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
            'states',
            'metric_filter_field','metric_filter_operator','metric_filter_source','metric_filter_value'];
        const known = ['my_work_assignments', 'attention_center'].includes(frm.doc.widget_key);
        const visible = Boolean(frm.__advanced_visible) || (!known && !['DocType', 'Report'].includes(frm.doc.data_source_type) && !frm.doc.provider_method);
        advanced.forEach(field => frm.toggle_display(field, visible));
        // Respect the source-specific form contract instead of exposing every
        // technical input at once (which previously overrode depends_on rules).
        const source = frm.doc.data_source_type;
        const grouped = source === 'DocType' && ['Chart', 'Table'].includes(frm.doc.widget_type);
        const recordList = source === 'DocType' && frm.doc.widget_type === 'List';
        frm.toggle_reqd('data_group_field', grouped);
        const show = {
            data_source_type: true,
            metric_source_doctype: source === 'DocType',
            source_filters: source === 'DocType',
            // Legacy text is retained in storage, never shown alongside the column table.
            list_columns: false,
            list_column_rows: recordList,
            list_order_by: recordList,
            record_action_type: recordList,
            chart_type: source === 'DocType' && frm.doc.widget_type === 'Chart',
            chart_palette: source === 'DocType' && frm.doc.widget_type === 'Chart',
            chart_color_1: source === 'DocType' && frm.doc.widget_type === 'Chart' && frm.doc.chart_palette === 'Custom',
            chart_color_2: source === 'DocType' && frm.doc.widget_type === 'Chart' && frm.doc.chart_palette === 'Custom',
            chart_color_3: source === 'DocType' && frm.doc.widget_type === 'Chart' && frm.doc.chart_palette === 'Custom',
            data_aggregate: source === 'DocType' && !grouped,
            data_value_field: source === 'Report' || (source === 'DocType' && frm.doc.data_aggregate === 'Sum'),
            data_group_field: grouped,
            data_report: source === 'Report',
            report_filter_rows: source === 'Report',
            data_report_filters_json: source === 'Report' && !(frm.doc.report_filter_rows || []).length,
            data_allow_empty_report_filters: source === 'Report',
            source_doctypes: source === 'Multiple DocTypes',
            multi_source_json: source === 'Multiple DocTypes' && !(frm.doc.source_doctypes || []).length
        };
        Object.entries(show).forEach(([field, enabled]) => frm.toggle_display(field, enabled));
        if (frm.__advanced_button_label) frm.remove_custom_button(frm.__advanced_button_label);
        const label = frm.__advanced_visible ? __('Hide advanced settings') : __('Show advanced settings');
        frm.__advanced_button_label = label;
        frm.add_custom_button(label, () => {
            frm.__advanced_visible = !Boolean(frm.__advanced_visible);
            frm.trigger('configure_advanced_fields');
        });
    },
    widget_key(frm) {
        if (frm.is_new() && frm.doc.widget_key && !frm.doc.label) {
            const suggested = frm.doc.widget_key.replace(/[_-]+/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
            frm.set_value('label', suggested);
        }
        frm.trigger('explain_supported_widget');
        frm.trigger('configure_advanced_fields');
        frm.trigger('load_metric_fields');
        frm.trigger('load_source_fields');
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

// The value editor is shared with Experience Settings. One typed control per filter row.
frappe.ui.form.on('QOrg Widget Filter', {
    form_render(frm, cdt, cdn) { qorg_dynamic_filter_value.widget_refresh(frm, cdt, cdn); },
    fieldname(frm, cdt, cdn) { qorg_dynamic_filter_value.widget_field_changed(frm, cdt, cdn); },
    operator(frm, cdt, cdn) { qorg_dynamic_filter_value.widget_refresh(frm, cdt, cdn); },
    value_source(frm, cdt, cdn) { qorg_dynamic_filter_value.widget_field_changed(frm, cdt, cdn); }
});
