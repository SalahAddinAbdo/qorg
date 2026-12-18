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
        const metrics = (response.metrics || []).filter(x => x && x.label);
        // Native work cards remain authoritative in Extend Defaults.
        // In Configured Only, native cards are hidden by modeVisibility below.
        const diagnostics = (response.metric_diagnostics || []).filter(x => x && x.label);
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
                const button = $('<button type="button" class="experience-configured-metric mw-workspace-metric qorg-wp-metric"></button>');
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
                if (unavailable || !['Open Filtered List', 'Open Report', 'Open Workspace', 'Filter My Work'].includes(item.click_action)) {
                    button.prop('disabled', true).attr('aria-disabled', 'true');
                } else {
                    button.on('click', () => {
                        const type = item.click_action;
                          if (type === 'Filter My Work' && item.work_filter) { root.trigger('qorg:work-filter', [item.work_filter]); return; }
                        if (type === 'Open Filtered List' && item.doctype) {
                            frappe.route_options = item.filters || {};
                            frappe.set_route('List', item.doctype);
                        } else if (type === 'Open Report' && item.click_reference) {
                            frappe.set_route('query-report', item.click_reference);
                        } else if (type === 'Open Workspace' && item.click_reference) {
                            frappe.set_route('Workspaces', item.click_reference);
                        }
                    });
                }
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
        const linked = (response.widget_metrics || []).filter(x => x && x.label);
        if (linked.length) {
            const section = $('<section class="experience-linked-widget-metrics" data-page-section="Widget Metric Cards" aria-label="Widget metric cards"></section>');
            linked.forEach(item => {
                const card = $('<button type="button" class="experience-linked-widget-card"></button>');
                $('<strong></strong>').text(String(item.value == null ? 0 : item.value)).appendTo(card);
                $('<span class="experience-linked-widget-title"></span>').text(__(item.label)).appendTo(card);
                $('<span class="experience-linked-widget-icon" aria-hidden="true"></span>').append($(makeIcon(item.icon))).appendTo(card);
                if (item.description) card.attr('title', __(item.description));
                if (item.click_action === 'Open Report' && item.click_reference) {
                    card.on('click', () => frappe.set_route('query-report', item.click_reference));
                } else if (item.click_action === 'Open Filtered List' && item.doctype && item.filters) card.on('click', () => {
                    frappe.route_options = item.filters;
                    frappe.set_route('List', item.doctype);
                });
                else card.prop('disabled', true);
                section.append(card);
            });
            const direct = root.children('.experience-configured-metrics');
            const native = root.find('.mw-summary,.eb-metrics').first();
            (direct.length ? direct : native.length ? native : header).after(section);
        }
        const content = (response.content_widgets || []).filter(w => w && ['chart', 'table'].includes(w.kind));
        if (content.length) {
            const groups = new Map();
            content.forEach(widget => {
                const placement = ['Automatic', 'After Metrics', 'Before Main Content', 'After Main Content'].includes(widget.placement)
                    ? widget.placement : 'Automatic';
                if (!groups.has(placement)) groups.set(placement, $('<section class="experience-content-widgets" data-page-section="Data Views" aria-label="Data views"></section>'));
                const container = groups.get(placement);
                const panel = $('<article class="experience-content-widget"></article>');
                $('<h3></h3>').text(__(widget.label || 'Data view')).appendTo(panel);
                if (widget.description) $('<p></p>').text(__(widget.description)).appendTo(panel);
                const rows = (widget.rows || []).slice(0, 20);
                if (widget.kind === 'table') {
                    const table = $('<table><thead><tr><th scope="col"></th><th scope="col"></th></tr></thead><tbody></tbody></table>');
                    table.find('th').eq(0).text(__(widget.label || 'Category'));
                    table.find('th').eq(1).text(__("Count"));
                    rows.forEach(r => {
                        const tr = $('<tr></tr>');
                        $('<td></td>').text(__(r.label)).appendTo(tr);
                        $('<td></td>').text(String(r.value)).appendTo(tr);
                        table.find('tbody').append(tr);
                    });
                    panel.append($('<div class="experience-content-scroll"></div>').append(table));
                } else {
                    const max = Math.max(1, ...rows.map(r => Number(r.value) || 0));
                    const bars = $('<div class="experience-content-bars" role="list"></div>');
                    rows.forEach(r => {
                        const line = $('<div class="experience-content-bar" role="listitem"></div>');
                        $('<span></span>').text(__(r.label)).appendTo(line);
                        const track = $('<div class="experience-content-track"></div>');
                        $('<span></span>').css('width', `${Math.max(0, Math.min(100, 100 * Number(r.value || 0) / max))}%`).appendTo(track);
                        line.append(track);
                        $('<strong></strong>').text(String(r.value)).appendTo(line);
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
            for (const [placement, container] of groups) {
                if (placement === 'Before Main Content' && main.length) main.before(container);
                else if (placement === 'After Main Content' && mainEnd.length) mainEnd.after(container);
                else afterMetrics.after(container);
            }
        }
        // Fixed page layouts: no section reordering or hiding from legacy rows.
        const modes = response.modes || {};
        for (const [kind, key, nativeSelector, configuredSelector] of [
            ['actions', 'Quick Actions', '.mw-quick-actions,.eb-native-actions', '.experience-configured-actions'],
            ['metrics', 'KPI Cards', '.mw-summary,.mw-more,.experience-executive-metrics,.ep-preview-summary', '.experience-configured-metrics']
        ]) {
            const visibility = modeVisibility(modes[kind]);
            const native = root.find(nativeSelector);
            const configured = root.find(configuredSelector);
            native.prop('hidden', !visibility.native);
            configured.prop('hidden', !visibility.configured);
            if (kind === 'metrics') root.find('.experience-linked-widget-metrics,.experience-content-widgets').prop('hidden', !visibility.configured);
        }

    }
    async function mount(root, page, options = {}) {
        const element = root && root[0];
        if (!element) return;
        const token = (requests.get(element) || 0) + 1;
        requests.set(element, token);
        try {
            const result = await frappe.call({method: 'qorg.qorg.experience.page_presentation.get_page_presentation', args: {page, company: options.company || null}});
            if (requests.get(element) !== token || !element.isConnected) return;
            render(root, result.message || {});
        } catch (error) {
            // Preserve last successful configuration on transient failures.
            // Built-in page sections remain usable if optional configuration fails.
        }
    }
    function invalidate(root) {
        const element = root && root[0];
        if (element) requests.set(element, (requests.get(element) || 0) + 1);
    }
    window.experiencePageComponents = {mount, invalidate, modeVisibility};
})();
