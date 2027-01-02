/* Shared, page-scoped presentation of configured actions and metrics. */
(function () {
    'use strict';
    const requests = new WeakMap();
    const sectionLayouts = new WeakMap();
    const allowed = new Set(['New Document', 'Open List', 'Open Report', 'Open Page', 'Open Workspace']);
    const MODES = new Set(['Extend Defaults', 'Defaults Only', 'Configured Only', 'Hide']);
    function modeVisibility(mode) {
        const value = MODES.has(mode) ? mode : 'Extend Defaults';
        return {native: value === 'Extend Defaults' || value === 'Defaults Only',
                configured: value === 'Extend Defaults' || value === 'Configured Only'};
    }
    function navigate(item) {
        if (!item || !allowed.has(item.action_type) || !item.target) return;
        switch (item.action_type) {
            case 'New Document': frappe.new_doc(item.target); break;
            case 'Open List': frappe.set_route('List', item.target); break;
            case 'Open Report': frappe.set_route('query-report', item.target); break;
            case 'Open Page': frappe.set_route(item.target); break;
            case 'Open Workspace': frappe.set_route('Workspaces', item.target); break;
        }
    }
    // Only navigate to destinations explicitly resolved by the permission-aware
    // page service. The list filters must be the filters used for the count.
    function resolvedDestination(item) {
        if (!item || item.unavailable) return null;
        const action = item.click_action;
        if (action === 'Open Filtered List' && typeof item.doctype === 'string' && item.doctype &&
                item.filters && typeof item.filters === 'object' && !Array.isArray(item.filters)) {
            return {action, target: item.doctype, filters: item.filters};
        }
        if (action === 'Open Report' && typeof item.click_reference === 'string' && item.click_reference &&
                !item.report_filters_unresolved && (!item.report_filters || (typeof item.report_filters === 'object' && !Array.isArray(item.report_filters)))) {
            return {action, target: item.click_reference, filters: item.filters || {}};
        }
        if (action === 'Open Workspace' && typeof item.click_reference === 'string' && item.click_reference)
            return {action, target: item.click_reference, filters: item.report_filters || {}};
        if (action === 'Filter My Work' && typeof item.work_filter === 'string' && item.work_filter)
            return {action, target: item.work_filter};
        return null;
    }
    function activateDestination(root, destination) {
        if (!destination) return;
        switch (destination.action) {
            case 'Open Filtered List':
                frappe.route_options = {...destination.filters};
                frappe.set_route('List', destination.target);
                break;
            case 'Open Report':
                frappe.route_options = {...(destination.filters || {})};
                frappe.set_route('query-report', destination.target);
                break;
            case 'Open Workspace': frappe.set_route('Workspaces', destination.target); break;
            case 'Filter My Work': root.trigger('qorg:work-filter', [destination.target]); break;
        }
    }
    async function showBreakdown(root, item, page, company) {
        if (!item || !item.row_id || !item.widget_definition || !page) return;
        try {
            const response = await frappe.call({
                method: 'qorg.qorg.experience.page_presentation.get_page_metric_breakdown',
                args: {page, row_id: item.row_id, company: company || null}
            });
            const result = response.message;
            if (!result || !Array.isArray(result.sources) || !result.sources.length) return;
            const dialog = new frappe.ui.Dialog({title: __(result.label || 'Indicator breakdown'), size: 'large'});
            themeDialog(dialog, root);
            const panel = $('<div class="experience-source-breakdown"></div>');
            $('<p></p>').text(__('Total') + ': ' + String(result.value ?? 0)).appendTo(panel);
            const list = $('<div class="experience-source-breakdown-list"></div>').appendTo(panel);
            result.sources.forEach(source => {
                if (!source.doctype || !source.filters || typeof source.filters !== 'object' || Array.isArray(source.filters)) return;
                const button = $('<button type="button" class="btn btn-default btn-sm experience-queue-action"></button>');
                button.text(__(source.doctype) + ' · ' + String(source.value ?? 0));
                button.on('click', () => {
                    frappe.route_options = {...source.filters};
                    dialog.hide();
                    frappe.set_route('List', source.doctype);
                });
                list.append(button);
            });
            dialog.$body.empty().append(panel);
            dialog.show();
        } catch (error) {
            frappe.msgprint(__('The indicator breakdown is unavailable for your current permissions.'));
        }
    }
    function makeIcon(name) {
        if (!name || !/^[\w-]{1,48}$/.test(name)) return '';
        return typeof frappe.utils.icon === 'function' ? frappe.utils.icon(name, 'sm') : '';
    }
    function hideNativeMetricContainers(root) {
        // Only retired native cards/charts. Keep every configured section,
        // the page header, actions, responsibilities, attention and activity.
        root.find('.mw-summary,.mw-more,.eb-metrics,.experience-analytics-panel').prop('hidden', true).hide();
    }
    function applySections(root, rows) {
        const element = root?.[0];
        if (!element || !Array.isArray(rows)) return;
        if (!element.matches('.experience-my-work,.experience-executive-brief')) return;
        sectionLayouts.set(element, rows);
        const overrides = new Map(rows.map(row => [row.key, row]));
        const defaultOrder = ['Header', 'Quick Actions', 'KPI Cards', 'Widget Metric Cards',
            'Responsibilities', 'Needs Attention', 'Analytics', 'Workload', 'Review Requests',
            'More Work Categories', 'Recent Activity', 'Additional Work Views', 'Data Views'];
        const rank = key => overrides.has(key) ? Number(overrides.get(key).sequence) || 0 :
            (defaultOrder.indexOf(key) + 1) * 10;
        // Executive panels participate directly in the two equal grid tracks,
        // whether or not a section layout has been explicitly configured.
        const grid = element.querySelector(':scope > .eb-grid');
        if (grid) {
            [...grid.children].forEach(node => grid.before(node));
            grid.remove();
        }
        element.classList.toggle('experience-sections-configured', rows.length > 0);
        element.querySelectorAll('[data-page-section]').forEach(node => {
            const row = overrides.get(node.dataset.pageSection);
            node.toggleAttribute('data-section-suppressed', !!row && !row.enabled);
        });
        // Keep quick actions within the header and preserve configured widget
        // placements unless the administrator explicitly orders Data Views.
        const nodes = [...element.children].filter(node =>
            defaultOrder.includes(node.dataset.pageSection) &&
            (node.dataset.pageSection !== 'Data Views' || overrides.has('Data Views')));
        const ordered = rows.length ? nodes.slice().sort((a, b) =>
            rank(a.dataset.pageSection) - rank(b.dataset.pageSection)) : nodes;
        const slots = nodes.map(node => {
            const marker = document.createComment('page section');
            node.before(marker);
            return marker;
        });
        slots.forEach((slot, index) => slot.replaceWith(ordered[index]));
        // Regardless of older section sequences or widget placement, both
        // kinds of metric card belong above operational tables and charts.
        // Visibility remains controlled by the saved section switches.
        const header = element.querySelector(':scope > header');
        let metricsEnd = header;
        if (header) {
            element.prepend(header);
            let anchor = header;
            for (const selector of ['.mw-filter-summary', '.experience-scope-notice', '.mw-partial:not(.eb-refresh-alert)']) {
                const notice = element.querySelector(':scope > ' + selector);
                if (notice) { anchor.after(notice); anchor = notice; }
            }
            for (const key of ['KPI Cards', 'Widget Metric Cards']) {
                [...element.children].filter(node => node.dataset.pageSection === key)
                    .forEach(node => { anchor.after(node); anchor = node; });
            }
            metricsEnd = anchor;
        }
        // These two operational panels form one two-column management row.
        // Keep their saved relative order, but do not let a full-width chart
        // split the pair and create two half-empty rows.
        const pairSelector = element.matches('.experience-executive-brief')
            ? '.experience-executive-attention,.eb-workload' : '.mw-responsibilities,.mw-attention';
        const pair = [...element.children].filter(node =>
            node.matches(pairSelector) && !node.hasAttribute('data-section-suppressed') && !node.hidden);
        element.classList.toggle('experience-has-operational-pair', pair.length === 2);
        if (element.matches('.experience-my-work')) {
            // The employee's actionable work is always the first content
            // immediately after both indicator bands. Saved visibility and
            // relative order remain intact; configured data views follow it.
            let anchor = metricsEnd;
            if (anchor) for (const panel of pair) {
                anchor.after(panel);
                anchor = panel;
            }
            [...element.children].filter(node => node.matches('.experience-content-widgets'))
                .forEach(node => element.append(node));
            return;
        }
        if (pair.length === 2) pair[0].after(pair[1]);
        // Filter-only renders preserve existing widget nodes. Restore their
        // configured placement after rebuilding the operational panels.
        if (!overrides.has('Data Views')) {
            const views = [...element.children].filter(node => node.matches('.experience-content-widgets'));
            const operational = [...element.children].filter(node =>
                node.matches('.mw-panel,.eb-workload') && !node.hidden && !node.hasAttribute('data-section-suppressed'));
            const top = [...element.children].filter(node =>
                node.matches('header,.mw-filter-summary,.experience-scope-notice,.mw-partial,.experience-configured-metrics,.experience-linked-widget-metrics')).pop();
            let afterMetrics = top, afterMain = operational[operational.length - 1] || top;
            for (const view of views) {
                if (view.dataset.widgetPlacement === 'After Main Content' && afterMain) {
                    afterMain.after(view); afterMain = view;
                } else if (view.dataset.widgetPlacement === 'Before Main Content' && operational.length) {
                    operational[0].before(view);
                } else if (afterMetrics) { afterMetrics.after(view); afterMetrics = view; }
            }
        }
    }

    function reapplySections(root) {
        applySections(root, sectionLayouts.get(root?.[0]) || []);
    }

    function contrastInk(color) {
        const match = String(color || '').trim().match(/^#([0-9a-f]{6})$/i);
        const rgb = match ? match[1].match(/../g).map(x => parseInt(x, 16)) :
            String(color || '').match(/^rgba?\(\s*(\d+(?:\.\d+)?)[, ]+\s*(\d+(?:\.\d+)?)[, ]+\s*(\d+(?:\.\d+)?)/)?.slice(1, 4).map(Number);
        if (!rgb) return '#ffffff';
        const l = rgb.map(x => x / 255).map(x => x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4);
        return .2126 * l[0] + .7152 * l[1] + .0722 * l[2] > .179 ? '#000000' : '#ffffff';
    }
    function themeDialog(dialog, root) {
        if (!dialog.$wrapper) return;
        dialog.$wrapper.addClass('experience-work-queue');
        if (!root?.[0] || typeof getComputedStyle !== 'function') return;
        const style = getComputedStyle(root[0]);
        for (const name of ['--qorg-wp-primary', '--qorg-wp-secondary', '--experience-action-ink',
            '--experience-action-hover-ink', '--experience-action-radius', '--experience-button-height']) {
            const value = style.getPropertyValue(name).trim();
            if (value) dialog.$wrapper[0].style.setProperty(name, value);
        }
    }
    function textWithTooltip(node, value) {
        return node.text(value).attr('title', value).attr('dir', 'auto');
    }
    function queueDate(value) {
        if (!value) return '';
        const raw = String(value);
        const iso = raw.match(/^\d{4}-\d{2}-\d{2}/)?.[0];
        return iso ? (frappe.datetime?.str_to_user?.(iso) || iso) : raw;
    }
    // Widget-defined record lists use the same panel/header/row geometry as
    // Needs attention. The server owns the fields, order, count and routes.
    function renderRecordPanel(panel, widget, rows) {
        panel.addClass('experience-record-panel mw-panel');
        if (widget.display_style === 'Compact List') panel.addClass('experience-record-panel-compact');
        const head = $('<div class="mw-panel-head"></div>').appendTo(panel);
        textWithTooltip($('<h3></h3>'), __(widget.label || 'Data view')).appendTo(head);
        const controls = $('<span class="mw-panel-controls"></span>').appendTo(head);
        const total = Math.max(rows.length, Number(widget.total) || 0);
        const showActions = widget.show_item_actions !== false;
        if (widget.show_item_count !== false) $('<span class="experience-record-count"></span>')
            .text(rows.length + ' / ' + total).appendTo(controls);
        if (showActions && total > rows.length && widget.list_source?.doctype) {
            $('<button type="button" class="experience-queue-action experience-record-view-all"></button>')
                .text(__('View all')).on('click', () => {
                    frappe.route_options = {...(widget.list_source.filters || {})};
                    frappe.set_route('List', widget.list_source.doctype);
                }).appendTo(controls);
        }
        if (widget.description) $('<p class="experience-record-description"></p>').text(__(widget.description)).appendTo(panel);
        if (!rows.length) {
            $('<p class="mw-empty" role="status"></p>').text(__('No data available for the selected filters.')).appendTo(panel);
            return;
        }
        const list = $('<div class="experience-record-list mw-items" role="list"></div>').appendTo(panel);
        rows.forEach(r => {
            const actionable = showActions && Array.isArray(r.route) && r.route.length === 3 &&
                r.route[0] === 'Form' && r.route[1] === r.doctype && r.route[2] === r.name;
            const entry = $('<div class="experience-record-list-item mw-item" role="listitem"></div>').appendTo(list);
            $('<span class="mw-status experience-record-dot" aria-hidden="true"></span>').appendTo(entry);
            const copy = $('<div class="experience-record-copy mw-item-text"></div>').appendTo(entry);
            textWithTooltip($('<strong class="experience-record-list-title"></strong>'), String(r.title || r.name || '')).appendTo(copy);
            const details = $('<div class="experience-record-list-details"></div>');
            if (r.columns && typeof r.columns === 'object' && !Array.isArray(r.columns)) {
                // Explicit order survives JSON key sorting. An empty selection
                // is intentional: never resurrect hidden status/due-date fields.
                const keys = Array.isArray(r.column_order) ? r.column_order : Object.keys(r.columns);
                keys.forEach(key => {
                    if (!Object.prototype.hasOwnProperty.call(r.columns, key)) return;
                    const value = r.columns[key];
                    const label = r.column_labels?.[key] || key.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
                    const display = value === null || value === undefined || value === '' ? '—' :
                        (['status', 'approval_status', 'workflow_state'].includes(key) ? __(String(value)) : String(value));
                    textWithTooltip($('<small></small>'), __(String(label)) + ': ' + display).appendTo(details);
                });
            } else {
                if (r.status) textWithTooltip($('<small></small>'), __(String(r.status))).appendTo(details);
                if (r.due_date) textWithTooltip($('<small></small>'), String(r.due_date)).appendTo(details);
            }
            copy.append(details);
            if (actionable) {
                entry.addClass('is-actionable');
                entry.on('click', event => { if (!$(event.target).closest('button').length) frappe.set_route(...r.route); });
                $('<button type="button" class="experience-record-open experience-queue-action mw-open-label"></button>')
                    .text(__('Open')).attr('aria-label', __('Open') + ' ' + String(r.title || r.name || ''))
                    .on('click', () => frappe.set_route(...r.route)).appendTo(entry);
            }
        });
    }
    function render(root, response) {
        root.find('.experience-configured-actions,.experience-configured-metrics,.experience-linked-widget-metrics,.experience-content-widgets').remove();
        const visual = response.visual || {};
        const hex = value => typeof value === 'string' && /^#[0-9a-f]{6}$/i.test(value);
        if (hex(visual.primary)) root[0].style.setProperty('--experience-accent', visual.primary);
        else root[0].style.removeProperty('--experience-accent');
        if (hex(visual.secondary)) root[0].style.setProperty('--experience-secondary', visual.secondary);
        else root[0].style.removeProperty('--experience-secondary');
        for (const [field, variable] of [['button_radius', '--experience-action-radius'], ['card_radius', '--experience-card-radius']]) {
            const number = Number(visual[field]);
            if (visual[field] !== null && visual[field] !== undefined && Number.isInteger(number) && number >= 0 && number <= 32)
                root[0].style.setProperty(variable, `${number}px`);
            else root[0].style.removeProperty(variable);
        }
        if (typeof getComputedStyle === 'function') {
            const theme = getComputedStyle(root[0]);
            root[0].style.setProperty('--experience-action-ink', contrastInk(theme.getPropertyValue('--qorg-wp-primary')));
            root[0].style.setProperty('--experience-action-hover-ink', contrastInk(theme.getPropertyValue('--qorg-wp-secondary')));
        }
        const height = Number(visual.button_height);
        if (Number.isInteger(height) && height >= 32 && height <= 64)
            root[0].style.setProperty('--experience-button-height', `${height}px`);
        else root[0].style.removeProperty('--experience-button-height');
        const header = root.children('header').first();
        if (!header.length) return;
        const actions = (response.actions || []).filter(x => x && allowed.has(x.action_type) && x.target);
        root.find('.experience-scope-notice').remove();
        if (response.scope_notice) {
            $('<p class="experience-scope-notice" role="status"></p>').text(__(response.scope_notice)).insertAfter(header);
        }
        // Page rows are the sole source for configured visual content.
        // Do not infer identity from a translated or duplicated label.
        const pageItems = Array.isArray(response.page_items) ? response.page_items : [];
        const page = root.hasClass('experience-executive-brief') ? 'executive-brief' :
            root.hasClass('experience-my-work') ? 'my-work-center' : 'experience-preview';
        const ordered = pageItems.filter(item => item && item.label).slice()
            .sort((a, b) => (Number(a.order) || 0) - (Number(b.order) || 0));
        const standard = ordered.filter(item => item.content_type === 'Metric' && item.card_design !== 'Summary Card');
        const summary = ordered.filter(item => item.content_type === 'Metric' && item.card_design === 'Summary Card');
        const metrics = standard;
        // The server resolves Page General settings; never hardcode four columns.
        const requestedColumns = Number(response.page_card_columns);
        const maxColumns = Number.isInteger(requestedColumns) ? Math.max(1, Math.min(4, requestedColumns)) : 4;
        function configureCardGrid(grid, count) {
            // A lone card always fills its row. Multiple cards respect the
            // configured maximum, while media queries reduce columns on phones.
            const columns = Math.max(1, Math.min(maxColumns, count));
            grid.css('--experience-grid-columns', String(columns));
            grid.attr('data-card-count', String(count));
        }

        const diagnostics = []; // Do not render diagnostics as extra metric cards.
        let anchor = header;
        if (actions.length) {
            const nav = $('<nav class="experience-configured-actions" data-page-section="Quick Actions" aria-label="Quick actions"></nav>');
            nav.attr('aria-label', __('Quick actions'));
            actions.forEach(item => {
                const button = $('<button type="button" class="experience-configured-action qorg-wp-action"></button>');
                const style = String(item.style || 'Secondary').toLowerCase();
                button.attr('data-style', ['primary', 'secondary', 'ghost'].includes(style) ? style : 'secondary');
                button.append($(makeIcon(item.icon)));
                $('<span></span>').text(__(item.label)).attr('title', __(item.label)).appendTo(button);
                button.on('click', () => navigate(item));
                nav.append(button);
            });
            if (root.hasClass('experience-my-work') || root.hasClass('experience-executive-brief')) {
                header.append(nav);
            } else {
                anchor.after(nav); anchor = nav;
            }
        }
        if (metrics.length || diagnostics.length) {
            const section = $('<section class="experience-configured-metrics" data-page-section="KPI Cards" aria-label="Additional indicators"></section>');
            section.attr('aria-label', __('Additional indicators'));
            configureCardGrid(section, metrics.length);
            metrics.forEach(item => {
                const unavailable = Boolean(item.unavailable);
                const button = $('<button type="button" class="experience-configured-metric mw-workspace-metric qorg-wp-metric experience-standard-card"></button>');
                // Both theme palettes are retained so switching theme does not require reloading the page.
                const palettes = [
                    ['light_colors', '--mw-metric-light-1', '--mw-metric-light-2'],
                    ['dark_colors', '--mw-metric-dark-1', '--mw-metric-dark-2']
                ];
                palettes.forEach(([key, first, second]) => {
                    const colors = item[key];
                    if (!Array.isArray(colors)) return;
                    [first, second].forEach((variable, index) => {
                        if (/^#[0-9a-f]{6}$/i.test(colors[index] || ''))
                            button[0].style.setProperty(variable, colors[index]);
                    });
                });
                $('<span class="experience-configured-metric-icon"></span>').append($(makeIcon(item.icon))).appendTo(button);
                $('<strong></strong>').text(unavailable ? __('Unavailable') : String(item.value == null ? 0 : item.value)).appendTo(button);
                $('<span></span>').text(__(item.label)).appendTo(button);
                const destination = resolvedDestination(item);
                if (!unavailable && item.click_action === 'Open Breakdown' && item.row_id && item.widget_definition)
                    button.on('click', () => showBreakdown(root, item, page, response.company));
                else if (!destination) button.prop('disabled', true).attr('aria-disabled', 'true');
                else button.on('click', () => activateDestination(root, destination));
                section.append(button);
            });
            diagnostics.forEach(item => {
                const card = $('<div class="experience-configured-metric experience-metric-unavailable" role="status"></div>');
                $('<strong></strong>').text(__(item.label)).appendTo(card);
                $('<span></span>').text(__(item.reason || 'Unavailable')).appendTo(card);
                section.append(card);
            });
            if (root.hasClass('experience-my-work')) {
                const summary = root.children('.mw-summary');
                (summary.length ? summary : header).after(section);
            } else {
                const native = root.find('.experience-executive-metrics').closest('.eb-metrics');
                (native.length ? native : anchor).after(section);
            }
        }
        // One Summary renderer for all supported pages, with native My Work DOM.
        const linked = summary;
        if (linked.length) {
            const section = $('<section class="experience-linked-widget-metrics experience-summary-host" data-page-section="Widget Metric Cards" aria-label="Widget metric cards"></section>');
            section.attr('aria-label', __('Widget metric cards'));
            const grid = $('<div class="mw-cards"></div>').appendTo(section);
            configureCardGrid(grid, linked.length);
            linked.forEach(item => {
                const card = $('<button type="button" class="mw-card mw-desktop-card qorg-home-metric qorg-home-metric--action"></button>');
                const unavailable = Boolean(item.unavailable);
                const value = unavailable ? __('Unavailable') : String(item.value == null ? 0 : item.value);
                $('<span class="mw-metric-icon qorg-home-metric__icon" aria-hidden="true"></span>')
                    .append($(makeIcon(item.icon || 'file-text'))).appendTo(card);
                $('<span class="mw-metric-label"></span>').text(__(item.label)).appendTo(card);
                $('<strong></strong>').text(value).appendTo(card);
                if (item.description) $('<small class="mw-metric-context"></small>').text(__(item.description)).appendTo(card);
                $('<span class="mw-metric-arrow" aria-hidden="true"></span>')
                    .append($(makeIcon('chevron-right'))).appendTo(card);
                const destination = resolvedDestination(item);
                if (!unavailable && item.click_action === 'Open Breakdown' && item.row_id && item.widget_definition)
                    card.on('click', () => showBreakdown(root, item, page, response.company));
                else if (!unavailable && destination)
                    card.on('click', () => activateDestination(root, destination));
                else card.prop('disabled', true).attr('aria-disabled', 'true');
                grid.append(card);
            });
            const direct = root.children('.experience-configured-metrics');
            const native = root.find('.mw-summary,.eb-metrics').first();
            (direct.length ? direct : native.length ? native : header).after(section);
        }
        const content = ordered.filter(w => w && ['Chart', 'Table', 'List'].includes(w.content_type)).map(w => ({...w, kind: w.content_type.toLowerCase()}));
        if (content.length) {
            const groups = new Map();
            content.forEach(widget => {
                const limit = Math.max(1, Math.min(50, Number(widget.item_limit) || 50));
                const rows = (Array.isArray(widget.rows) ? widget.rows : []).slice(0, widget.kind === 'list' ? limit : 20);
                if (widget.kind === 'list' && !rows.length && widget.show_empty_state === false) return;
                const placement = ['Automatic', 'After Metrics', 'Before Main Content', 'After Main Content'].includes(widget.placement)
                    ? widget.placement : 'Automatic';
                if (!groups.has(placement)) groups.set(placement, $('<section class="experience-content-widgets" data-page-section="Data Views" aria-label="Data views"></section>').attr('data-widget-placement', placement));
                const container = groups.get(placement);
                container.attr('aria-label', __('Data views'));
                const panel = $('<article class="experience-content-widget"></article>');
                if (widget.display_width === 'Full Width') panel.addClass('experience-content-widget-full');
                if (widget.kind === 'list') {
                    renderRecordPanel(panel, widget, rows);
                    container.append(panel);
                    return;
                }
                $('<h3></h3>').text(__(widget.label || 'Data view')).appendTo(panel);
                if (widget.description) $('<p></p>').text(__(widget.description)).appendTo(panel);
                if (Number(widget.omitted_count) > 0) rows.push({label: 'Other categories', value: Number(widget.omitted_count), aggregate: true});
                if (!rows.length) {
                    $('<p class="experience-content-empty" role="status"></p>')
                        .text(__("No data available for the selected filters."))
                        .appendTo(panel);
                    container.append(panel);
                    return;
                }
                const openGroup = (row) => {
                    const drill = widget.drilldown;
                    if (!drill || !drill.doctype || !drill.group_field || !row ||
                        row.aggregate || row.label == null || row.label === '' || row.label === 'Not Set') return false;
                    // The server supplies the permission-checked source and effective filters.
                    frappe.route_options = {...(drill.filters || {}), [drill.group_field]: ['=', row.label]};
                    frappe.set_route('List', drill.doctype);
                    return true;
                };
                const canDrill = row => Boolean(widget.drilldown && row && !row.aggregate && row.label != null &&
                    row.label !== '' && row.label !== 'Not Set');
                if (widget.kind === 'table') {
                    const table = $('<table><thead><tr><th scope="col"></th><th scope="col"></th></tr></thead><tbody></tbody></table>');
                    table.find('th').eq(0).text(__(widget.label || 'Category'));
                    table.find('th').eq(1).text(__("Count"));
                    rows.forEach(r => {
                        const tr = $('<tr></tr>');
                        $('<td></td>').text(__(r.label)).appendTo(tr);
                        $('<td></td>').text(String(r.value)).appendTo(tr);
                        if (canDrill(r)) {
                            tr.addClass('is-actionable').attr('tabindex', '0').attr('role', 'link');
                            tr.on('click', () => openGroup(r));
                            tr.on('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openGroup(r); } });
                        }
                        table.find('tbody').append(tr);
                    });
                    panel.append($('<div class="experience-content-scroll"></div>').append(table));
                } else {
                    const max = Math.max(1, ...rows.map(r => Number(r.value) || 0));
                    const total = rows.reduce((sum, r) => sum + Math.max(0, Number(r.value) || 0), 0);
                    const chartType = ['Bar', 'Horizontal Bar', 'Donut'].includes(widget.chart_type) ? widget.chart_type : 'Bar';
                    const palette = ['Theme', 'Primary', 'Secondary', 'Custom'].includes(widget.chart_palette) ? widget.chart_palette : 'Theme';
                    const bars = $('<div class="experience-content-bars" role="list"></div>');
                    bars.attr('data-chart-type', chartType).attr('data-chart-palette', palette);
                    const configuredColors = palette === 'Custom' && Array.isArray(widget.chart_colors) ? widget.chart_colors.filter(c => /^#[0-9a-fA-F]{6}$/.test(c)) : [];
                    if (chartType === 'Donut') {
                        const donut = $('<div class="experience-donut-layout"></div>');
                        const ring = $('<div class="experience-donut-single" role="img"></div>');
                        const positive = rows.map(r => Math.max(0, Number(r.value) || 0));
                        const count = positive.reduce((a, b) => a + b, 0);
                        const colors = positive.map((_, i) => configuredColors[i % configuredColors.length] ||
                            ['var(--primary)', 'var(--secondary-color,var(--blue-400))', 'var(--green-500,#37a477)', 'var(--orange-500,#dd9751)', 'var(--purple-400,#906dc0)'][i % 5]);
                        let cursor = 0;
                        const stops = positive.map((value, i) => {
                            const start = cursor;
                            cursor += count ? value / count * 100 : 0;
                            return `${colors[i]} ${start.toFixed(4)}% ${cursor.toFixed(4)}%`;
                        });
                        ring.css('background', count ? `conic-gradient(${stops.join(', ')})` : 'var(--control-bg,var(--border-color))');
                        ring.attr('aria-label', rows.map((r, i) => `${__(r.label)}: ${positive[i]}`).join(', '));
                        $('<span class="experience-donut-total"></span>').text(String(count)).appendTo(ring);
                        donut.append(ring);
                        const legend = $('<div class="experience-donut-legend" role="list"></div>');
                        rows.forEach((r, i) => {
                            const item = $('<div class="experience-donut-legend-item" role="listitem"></div>');
                            $('<span class="experience-donut-swatch" aria-hidden="true"></span>').css('background', colors[i]).appendTo(item);
                            $('<span></span>').text(__(r.label)).appendTo(item);
                            $('<strong></strong>').text(String(r.value)).appendTo(item);
                            if (canDrill(r)) {
                                item.addClass('is-actionable').attr('tabindex', '0').attr('role', 'link');
                                item.on('click', () => openGroup(r));
                                item.on('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openGroup(r); } });
                            }
                            legend.append(item);
                        });
                        donut.append(legend);
                        panel.append(donut);
                    } else rows.forEach((r, index) => {
                        const line = $('<div class="experience-content-bar" role="listitem"></div>');
                        if (configuredColors.length) line.css('--experience-chart-accent', configuredColors[index % configuredColors.length]);
                        $('<span></span>').text(__(r.label)).appendTo(line);
                        const track = $('<div class="experience-content-track"></div>');
                        $('<span></span>').css('width', `${Math.max(0, Math.min(100, 100 * Number(r.value || 0) / max))}%`).appendTo(track);
                        line.append(track);
                        $('<strong></strong>').text(String(r.value)).appendTo(line);
                        if (canDrill(r)) {
                            line.addClass('is-actionable').attr('tabindex', '0').attr('role', 'link');
                            line.on('click', () => openGroup(r));
                            line.on('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openGroup(r); } });
                        }
                        bars.append(line);
                    });
                    panel.append(bars);
                }
                container.append(panel);
            });
            const metricsAnchor = root.children('.experience-linked-widget-metrics,.experience-configured-metrics').last();
            const nativeAnchor = root.find('.mw-summary,.eb-metrics').first();
            const afterMetrics = metricsAnchor.length ? metricsAnchor : nativeAnchor.length ? nativeAnchor : header;
            const main = root.find('.mw-responsibilities,.mw-attention,.experience-executive-attention,.eb-workload,.ep-preview-summary').first();
            const mainEnd = root.find('.mw-responsibilities,.mw-attention,.mw-review,.mw-more-records,.mw-widgets,.mw-recent,.eb-grid,.experience-analytics-panel,.eb-workload,.experience-executive-attention').last();
            // Advance each insertion anchor so multiple groups retain their configured order.
            let metricsInsertionAnchor = afterMetrics;
            let mainEndInsertionAnchor = mainEnd;
            for (const [placement, container] of groups) {
                if (placement === 'Before Main Content' && main.length) main.before(container);
                else if (placement === 'After Main Content' && mainEndInsertionAnchor.length) {
                    mainEndInsertionAnchor.after(container);
                    mainEndInsertionAnchor = container;
                } else {
                    metricsInsertionAnchor.after(container);
                    metricsInsertionAnchor = container;
                }
            }
        }
        hideNativeMetricContainers(root);
        // Fixed page layouts remain the fallback; saved operational sections override them.
        const modes = response.modes || {};
        const visibility = modeVisibility(modes.actions);
        root.find('.mw-quick-actions,.eb-native-actions').prop('hidden', !visibility.native);
        root.find('.experience-configured-actions').prop('hidden', !visibility.configured);
        sectionLayouts.delete(root[0]);
        root.removeClass('experience-sections-configured');
        applySections(root, response.sections || []);


    }
    async function mount(root, page, options = {}) {
        const element = root && root[0];
        if (!element) return;
        // Hide before awaiting the request, including failed/retried requests.
        // Never fall back to native or stale counters.
        hideNativeMetricContainers(root);
        const token = (requests.get(element) || 0) + 1;
        requests.set(element, token);
        try {
            const result = options.presentation != null ? {message: options.presentation} :
                await (options.prefetched || frappe.call({method: 'qorg.qorg.experience.page_presentation.get_page_presentation', args: {page, company: options.company || null}}));
            if (requests.get(element) !== token || !element.isConnected) return;
            root.find('.experience-presentation-error').remove();
            render(root, result.message || {});
        } catch (error) {
            if (requests.get(element) !== token || !element.isConnected) return;
            // Never silently replace a failed settings request with stale counters.
            // Keep work lists, header and actions intact and provide a retry path.
            root.find('.experience-presentation-error').remove();
            const notice = $('<div class="experience-presentation-error" role="alert"></div>');
            $('<span></span>').text(__("Page content could not be loaded. Please retry.")).appendTo(notice);
            $('<button type="button" class="btn btn-default btn-xs"></button>')
                .text(__("Retry"))
                .on('click', () => mount(root, page, {...options, prefetched: null, presentation: null}))
                .appendTo(notice);
            root.prepend(notice);

        }
    }
    function invalidate(root) {
        const element = root && root[0];
        if (element) requests.set(element, (requests.get(element) || 0) + 1);
    }
    function openWorkQueue(title, method, args = {}, root) {
        // Only the two trusted, server-scoped queue endpoints are accepted.
        if (!['qorg.qorg.experience.my_work.get_my_work_items',
              'qorg.qorg.experience.executive_brief.get_attention_items'].includes(method)) return;
        const dialog = new frappe.ui.Dialog({title: __(title), size: 'large',
            fields: [{fieldname: 'queue', fieldtype: 'HTML'}]});
        themeDialog(dialog, root);
        const container = dialog.fields_dict.queue.$wrapper;
        let start = 0, generation = 0;
        const pageLength = 25;
        async function load() {
            const token = ++generation;
            container.empty().append($('<p role="status"></p>').text(__('Loading...')));
            try {
                const response = await frappe.call({method, args: {...args, start, page_length: pageLength}});
                if (token !== generation) return;
                const data = response.message || {};
                const items = Array.isArray(data.items) ? data.items : [];
                const total = Number(data.total) || 0;
                container.empty();
                if (data.partial) $('<p class="text-warning" role="alert"></p>').text(__('Some work sources could not be loaded.')).appendTo(container);
                $('<p role="status"></p>').text(total ? `${start + 1}–${start + items.length} / ${total}` : __('No matching records.')).appendTo(container);
                const list = $('<div class="experience-record-list"></div>').appendTo(container);
                items.forEach(item => {
                    const row = $('<div class="experience-record-list-item"></div>').appendTo(list);
                    const details = $('<div class="experience-record-list-details"></div>').appendTo(row);
                    textWithTooltip($('<strong></strong>'), String(item.label || item.key || '')).appendTo(details);
                    const description = item.description || (item.provider === 'todo' ? __('Assigned work') : '');
                    const date = queueDate(item.due_date);
                    textWithTooltip($('<small></small>'), [description, date].filter(Boolean).join(' · '))
                        .attr('title', [description, item.due_date].filter(Boolean).join(' · ')).appendTo(details);
                    if (Array.isArray(item.route) && item.route.length === 3 && item.route[0] === 'Form') {
                        $('<button type="button" class="btn btn-default btn-sm experience-queue-action"></button>').text(__('Open'))
                            .on('click', () => {dialog.hide(); frappe.set_route(...item.route);}).appendTo(row);
                    }
                });
                const controls = $('<div class="mt-3"></div>').appendTo(container);
                $('<button type="button" class="btn btn-default btn-sm mr-2 experience-queue-action"></button>').text(__('Previous'))
                    .prop('disabled', start === 0).on('click', () => {start = Math.max(0, start - pageLength); load();}).appendTo(controls);
                $('<button type="button" class="btn btn-default btn-sm experience-queue-action"></button>').text(__('Next'))
                    .prop('disabled', start + items.length >= total).on('click', () => {start += pageLength; load();}).appendTo(controls);
            } catch (error) {
                if (token === generation) container.empty().append($('<p role="alert"></p>').text(__('Unable to load work records.')));
            }
        }
        dialog.show();
        load();
    }
    window.experiencePageComponents = {mount, invalidate, modeVisibility, openWorkQueue, reapplySections, themeDialog, contrastInk};
})();
