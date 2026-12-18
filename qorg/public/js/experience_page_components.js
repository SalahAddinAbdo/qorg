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
        root.find('.experience-configured-actions,.experience-configured-metrics').remove();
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
                if (unavailable || !['Open Filtered List', 'Open Report', 'Open Workspace'].includes(item.click_action)) {
                    button.prop('disabled', true).attr('aria-disabled', 'true');
                } else {
                    button.on('click', () => {
                        const type = item.click_action;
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
                anchor.after(section);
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
