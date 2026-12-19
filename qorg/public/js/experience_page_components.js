/* Shared, page-scoped presentation of configured actions and metrics. */
(function () {
    'use strict';
    const requests = new WeakMap();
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
            const panel = $('<div class="experience-source-breakdown"></div>');
            $('<p></p>').text(__('Total') + ': ' + String(result.value ?? 0)).appendTo(panel);
            const list = $('<div class="experience-source-breakdown-list"></div>').appendTo(panel);
            result.sources.forEach(source => {
                if (!source.doctype || !source.filters || typeof source.filters !== 'object' || Array.isArray(source.filters)) return;
                const button = $('<button type="button" class="btn btn-default btn-sm"></button>');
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
        const height = Number(visual.button_height);
        if (Number.isInteger(height) && height >= 32 && height <= 64)
            root[0].style.setProperty('--experience-button-height', `${height}px`);
        else root[0].style.removeProperty('--experience-button-height');
        const header = root.children('header').first();
        if (!header.length) return;
        const actions = (response.actions || []).filter(x => x && allowed.has(x.action_type) && x.target);
        root.find('.experience-scope-notice').remove();
        if (response.scope_notice && root.hasClass('experience-my-work')) {
            $('<p class="experience-scope-notice" role="status"></p>').text(__(response.scope_notice)).insertAfter(root.children('.mw-summary'));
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
        const diagnostics = []; // Do not render diagnostics as extra metric cards.
        let anchor = header;
        if (actions.length) {
            const nav = $('<nav class="experience-configured-actions" data-page-section="Quick Actions" aria-label="Quick actions"></nav>');
            actions.forEach(item => {
                const button = $('<button type="button" class="experience-configured-action qorg-wp-action"></button>');
                const style = String(item.style || 'Secondary').toLowerCase();
                button.attr('data-style', ['primary', 'secondary', 'ghost'].includes(style) ? style : 'secondary');
                button.append($(makeIcon(item.icon)));
                $('<span></span>').text(__(item.label)).appendTo(button);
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
        // Widget-linked metrics form the second row, preserving the established
        // summary-card appearance and the row-level title/icon overrides.
        // Summary Card on My Work reuses the *same* DOM classes and layout
        // primitives as the native mw-card, not a look-alike CSS redesign.
        const linked = summary;
        if (linked.length) {
            const nativeSummary = root.hasClass('experience-my-work');
            const section = $('<section class="experience-linked-widget-metrics" data-page-section="Widget Metric Cards" aria-label="Widget metric cards"></section>');
            const grid = nativeSummary ? $('<div class="mw-cards"></div>').appendTo(section) : section;
            linked.forEach(item => {
                const unavailable = Boolean(item.unavailable);
                const card = nativeSummary
                    ? $('<button type="button" class="mw-card mw-desktop-card qorg-home-metric qorg-home-metric--action"></button>')
                    : $('<button type="button" class="experience-linked-widget-card"></button>');
                const value = unavailable ? __('Unavailable') : String(item.value == null ? 0 : item.value);
                if (nativeSummary) {
                    $('<span class="mw-metric-icon qorg-home-metric__icon" aria-hidden="true"></span>')
                        .append($(makeIcon(item.icon || 'file-text'))).appendTo(card);
                    $('<span class="mw-metric-label"></span>').text(__(item.label)).appendTo(card);
                    $('<strong></strong>').text(value).appendTo(card);
                    if (item.description) $('<small class="mw-metric-context"></small>').text(__(item.description)).appendTo(card);
                    $('<span class="mw-metric-arrow" aria-hidden="true"></span>')
                        .append($(makeIcon('chevron-right'))).appendTo(card);
                } else {
                    $('<strong></strong>').text(value).appendTo(card);
                    $('<span class="experience-linked-widget-title"></span>').text(__(item.label)).appendTo(card);
                    $('<span class="experience-linked-widget-icon" aria-hidden="true"></span>')
                        .append($(makeIcon(item.icon))).appendTo(card);
                    if (item.description) card.attr('title', __(item.description));
                }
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
                const placement = ['Automatic', 'After Metrics', 'Before Main Content', 'After Main Content'].includes(widget.placement)
                    ? widget.placement : 'Automatic';
                if (!groups.has(placement)) groups.set(placement, $('<section class="experience-content-widgets" data-page-section="Data Views" aria-label="Data views"></section>'));
                const container = groups.get(placement);
                const panel = $('<article class="experience-content-widget"></article>');
                if (widget.display_width === 'Full Width') panel.addClass('experience-content-widget-full');
                $('<h3></h3>').text(__(widget.label || 'Data view')).appendTo(panel);
                if (widget.description) $('<p></p>').text(__(widget.description)).appendTo(panel);
                const rows = (Array.isArray(widget.rows) ? widget.rows : []).slice(0, 20);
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
                        row.label == null || row.label === '' || row.label === 'Not Set') return false;
                    // The server supplies the permission-checked source and effective filters.
                    frappe.route_options = {...(drill.filters || {}), [drill.group_field]: ['=', row.label]};
                    frappe.set_route('List', drill.doctype);
                    return true;
                };
                const canDrill = row => Boolean(widget.drilldown && row && row.label != null &&
                    row.label !== '' && row.label !== 'Not Set');
                if (widget.kind === 'list') {
                    const list = $('<div class="experience-record-list" role="list"></div>');
                    rows.forEach(r => {
                        const entry = $('<div class="experience-record-list-item" role="listitem"></div>');
                        const button = $('<button type="button" class="btn btn-default btn-sm"></button>').text(r.title || r.name || __('Record'));
                        if (Array.isArray(r.route) && r.route.length === 3 && r.route[0] === 'Form' && r.route[1] === r.doctype && r.route[2] === r.name)
                            button.on('click', () => frappe.set_route(...r.route));
                        else button.prop('disabled', true);
                        entry.append(button);
                        if (r.status) $('<span></span>').text(String(r.status)).appendTo(entry);
                        if (r.due_date) $('<small></small>').text(String(r.due_date)).appendTo(entry);
                        list.append(entry);
                    });
                    panel.append(list);
                } else if (widget.kind === 'table') {
                    const table = $('<table><thead><tr><th scope="col"></th><th scope="col"></th></tr></thead><tbody></tbody></table>');
                    table.find('th').eq(0).text(__(widget.label || 'Category'));
                    table.find('th').eq(1).text(__("Count"));
                    rows.forEach(r => {
                        const tr = $('<tr></tr>');
                        $('<td></td>').text(__(r.label)).appendTo(tr);
                        $('<td></td>').text(String(r.value)).appendTo(tr);
                        if (canDrill(r)) {
                            tr.attr('tabindex', '0').attr('role', 'link');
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
                    const palette = ['Theme', 'Primary', 'Secondary'].includes(widget.chart_palette) ? widget.chart_palette : 'Theme';
                    const bars = $('<div class="experience-content-bars" role="list"></div>');
                    bars.attr('data-chart-type', chartType).attr('data-chart-palette', palette);
                    rows.forEach(r => {
                        const line = $('<div class="experience-content-bar" role="listitem"></div>');
                        $('<span></span>').text(__(r.label)).appendTo(line);
                        const track = $('<div class="experience-content-track"></div>');
                        $('<span></span>').css('width', `${Math.max(0, Math.min(100, 100 * Number(r.value || 0) / max))}%`).appendTo(track);
                        if (chartType === 'Donut') {
                            track.addClass('experience-content-ring');
                            track.attr('role', 'img').attr('aria-label', __(r.label) + ': ' + String(r.value));
                            track.css('--experience-ring-percent', (total > 0 ? Math.max(0, Math.min(100, 100 * Math.max(0, Number(r.value) || 0) / total)) : 0) + '%');
                        }
                        line.append(track);
                        $('<strong></strong>').text(String(r.value)).appendTo(line);
                        if (canDrill(r)) {
                            line.attr('tabindex', '0').attr('role', 'link');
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
            const main = root.find('.mw-responsibilities,.experience-executive-attention,.ep-preview-summary').first();
            const mainEnd = root.find('.mw-attention,.eb-grid,.experience-executive-analytics').last();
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
        // Reversible My Work migration: retire native cards only after server
        // confirms the explicit settings switch and complete row coverage.
        if (root.hasClass('experience-my-work')) {
            const managed = response.my_work_cards_managed === true;
            root.find('.mw-summary,.mw-more').prop('hidden', managed);
        }
        // Executive Brief metrics and built-in distribution are not managed rows.
        // Hide them only after a successful settings response; never on API failure.
        if (root.hasClass('experience-executive-brief')) {
            root.find('.eb-metrics,.experience-analytics-panel').prop('hidden', true);
        }
        // Fixed page layouts: no section reordering or hiding from legacy rows.
        const modes = response.modes || {};
        const visibility = modeVisibility(modes.actions);
        root.find('.mw-quick-actions,.eb-native-actions').prop('hidden', !visibility.native);
        root.find('.experience-configured-actions').prop('hidden', !visibility.configured);


    }
    async function mount(root, page, options = {}) {
        const element = root && root[0];
        if (!element) return;
        // Hide unmanaged Executive indicators before the async settings request,
        // preventing a transient flash of cards absent from the settings table.
        if (root.hasClass('experience-executive-brief'))
            root.find('.eb-metrics,.experience-analytics-panel').prop('hidden', true);
        const token = (requests.get(element) || 0) + 1;
        requests.set(element, token);
        try {
            const result = await frappe.call({method: 'qorg.qorg.experience.page_presentation.get_page_presentation', args: {page, company: options.company || null}});
            if (requests.get(element) !== token || !element.isConnected) return;
            root.find('.experience-presentation-error').remove();
            render(root, result.message || {});
        } catch (error) {
            if (requests.get(element) !== token || !element.isConnected) return;
            // Never silently replace a failed settings request with stale counters.
            // Keep native My Work navigation intact and provide a retry path.
            root.find('.experience-presentation-error').remove();
            const notice = $('<div class="experience-presentation-error" role="alert"></div>');
            $('<span></span>').text(__("Page content could not be loaded. Please retry.")).appendTo(notice);
            $('<button type="button" class="btn btn-default btn-xs"></button>')
                .text(__("Retry"))
                .on('click', () => mount(root, page, options))
                .appendTo(notice);
            root.prepend(notice);
            if (root.hasClass('experience-executive-brief'))
                root.find('.eb-metrics,.experience-analytics-panel').prop('hidden', true);
        }
    }
    function invalidate(root) {
        const element = root && root[0];
        if (element) requests.set(element, (requests.get(element) || 0) + 1);
    }
    window.experiencePageComponents = {mount, invalidate, modeVisibility};
})();
