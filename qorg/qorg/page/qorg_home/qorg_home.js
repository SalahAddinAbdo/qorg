frappe.pages["qorg-home"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({
        parent: wrapper,
        title: __("Organization Overview"),
        single_column: true,
    });
    wrapper.qorg_home = new QOrgHome(page, wrapper);
};

frappe.pages["qorg-home"].on_page_show = function (wrapper) {
    wrapper.qorg_home?.refresh();
};

class QOrgHome {
    constructor(page, wrapper) {
        this.page = page;
        this.wrapper = wrapper;
        this.company = frappe.defaults.get_user_default("Company") || null;
        this.request_id = 0;
        this.device_class = this.get_device_class();
        this.$root = $("<section class='qorg-smart-home' aria-live='polite'></section>").appendTo(page.main);
        this.page.set_primary_action(__("Refresh"), () => this.refresh(), "refresh");
        this.page.add_menu_item(__("Back to Apps"), () => frappe.set_route("desktop"));
        this.resize_handler = frappe.utils.debounce(() => {
            const next = this.get_device_class();
            if (next !== this.device_class) {
                this.device_class = next;
                this.refresh();
            }
        }, 250);
        window.addEventListener("resize", this.resize_handler, { passive: true });
        frappe.realtime?.on?.("qorg_experience_config_changed", () => {
            window.qorgQuickCreateAction?.refresh?.();
            window.qorgOpenAction?.refresh?.();
            if (frappe.get_route()?.[0] === "qorg-home") this.refresh();
        });
    }

    get_device_class() {
        const width = Math.max(document.documentElement.clientWidth || 0, window.innerWidth || 0);
        if (width < 768) return "Mobile";
        if (width < 1200) return "Tablet";
        return "Desktop";
    }

    formatted_updated_at(value) {
        if (!value) return "";
        const parsed = frappe.datetime.str_to_obj(value);
        return parsed ? frappe.datetime.prettyDate(parsed) : "";
    }

    async refresh() {
        const request_id = ++this.request_id;
        this.render_loading();
        try {
            const response = await frappe.call({
                method: "qorg.qorg.experience.api.get_effective_experience",
                args: {
                    company: this.company,
                    language: frappe.boot?.lang === "ar" ? "Arabic" : "English",
                    device_class: this.get_device_class(),
                },
                freeze: false,
            });
            if (request_id !== this.request_id) return;
            this.render(response.message || {});
        } catch (error) {
            if (request_id !== this.request_id) return;
            this.render_error(error);
        }
    }

    render_loading() {
        this.$root.attr("aria-busy", "true").html(`
            <div class="qorg-home-skeleton qorg-home-skeleton--hero"></div>
            <div class="qorg-home-skeleton-grid">
                ${Array.from({ length: 6 }, () => '<div class="qorg-home-skeleton qorg-home-skeleton--card"></div>').join("")}
            </div>
        `);
    }

    render(config) {
        this.$root.attr("aria-busy", "false");
        const presentation = config.presentation || {};
        this.apply_default_theme(presentation.theme_mode);
        this.$root.attr({
            "data-qorg-density": frappe.scrub(presentation.density || "Comfortable"),
            "data-qorg-card-variant": frappe.scrub(presentation.card_variant || "Standard"),
            "data-qorg-mobile-layout": frappe.scrub(presentation.mobile_layout || "Responsive Grid"),
        });
        if (!config.enabled) {
            this.render_standard_fallback();
            return;
        }
        const profile = frappe.utils.escape_html(config.profile || __("Default Experience"));
        const company = frappe.utils.escape_html(config.company || frappe.defaults.get_user_default("Company") || __("All Companies"));
        const modules = Array.isArray(config.modules) ? config.modules : [];
        this.$root.html(`
            <header class="qorg-home-hero qorg-overview-hero">
                <div class="qorg-overview-hero__copy">
                    <p class="qorg-home-eyebrow">${frappe.utils.escape_html(__("Organization overview"))}</p>
                    <h2>${frappe.utils.escape_html(this.greeting())}</h2>
                    <p class="qorg-home-context">${profile} · ${company}</p>
                    <p class="qorg-home-updated">${frappe.utils.escape_html(__("Last updated"))}: ${frappe.utils.escape_html(this.formatted_updated_at(config.generated_at))}</p>
                </div>
                <div class="qorg-overview-hero__aside">
                    <div class="qorg-home-company-slot"></div>
                    <dl class="qorg-overview-summary" aria-label="${frappe.utils.escape_html(__("Overview summary"))}">
                        <div><dt>${frappe.utils.escape_html(__("Areas"))}</dt><dd>${modules.length}</dd></div>
                        <div><dt>${frappe.utils.escape_html(__("Needs attention"))}</dt><dd>${Number(config.attention?.total || 0)}</dd></div>
                        <div><dt>${frappe.utils.escape_html(__("Quick actions"))}</dt><dd>${Array.isArray(config.quick_actions) ? config.quick_actions.length : 0}</dd></div>
                    </dl>
                </div>
            </header>
            <section class="qorg-home-section" aria-labelledby="qorg-home-modules-title">
                <div class="qorg-home-section-heading">
                    <div>
                        <h3 id="qorg-home-modules-title">${frappe.utils.escape_html(__("Modules"))}</h3>
                        <p>${frappe.utils.escape_html(__("Open the areas prioritized for your role and organization."))}</p>
                    </div>
                </div>
                <div class="qorg-home-module-grid"></div>
            </section>
        `);
        this.render_company_selector(config);
        const $grid = this.$root.find(".qorg-home-module-grid");
        if (!modules.length) {
            $grid.replaceWith(this.empty_state());
        } else {
            for (const module of modules) {
                const counter = config.module_counters?.[module.key] || {};
                $grid.append(this.module_card(module, counter));
            }
        }
        this.render_role_snapshot(config.role_snapshot);
        this.render_v2_sections(config);
        this.render_mobile_navigation(config);
    }

    async apply_default_theme(mode) {
        const userMode = frappe.boot?.user?.desk_theme || "Automatic";
        const target = mode === "System" ? "Automatic" : mode;
        if (userMode !== "Automatic" || !["Automatic", "Light", "Dark"].includes(target)) return;
        if (this.applied_profile_theme === target) return;
        this.applied_profile_theme = target;
        if (target === "Automatic") return;
        try {
            await frappe.call({ method: "frappe.core.doctype.user.user.switch_theme", args: { theme: target } });
            window.location.reload();
        } catch (error) {
            console.error("Q Org: profile default theme could not be applied.", error);
        }
    }

    render_mobile_navigation(config) {
        if (!config.presentation?.show_mobile_navigation) return;
        const modules = (config.modules || []).filter((row) => row.show_on_mobile && row.route).slice(0, 5);
        if (!modules.length) return;
        const items = modules.map((row) => {
            const label = frappe.utils.escape_html(__(row.label || row.key || ""));
            const route = frappe.utils.escape_html(row.route);
            const icon = frappe.utils.icon("folder-normal", "sm");
            return `<a class="qorg-home-mobile-nav__item" href="${route}" aria-label="${label}">${icon}<span>${label}</span></a>`;
        }).join("");
        this.$root.append(`<nav class="qorg-home-mobile-nav" style="--qorg-mobile-nav-count:${modules.length}" aria-label="${frappe.utils.escape_html(__("Primary workspace navigation"))}">${items}</nav>`);
    }

    render_company_selector(config) {
        const companies = Array.isArray(config.companies) ? config.companies : [];
        if (!config.sections?.company_selector || companies.length < 2) return;
        const $select = $(`<label class="qorg-home-company-picker"><span>${frappe.utils.escape_html(__("Company"))}</span><select class="form-control" aria-label="${frappe.utils.escape_html(__("Company"))}"></select></label>`);
        for (const item of companies) {
            const name = item.name || item.company_name;
            $("<option>").val(name).text(item.company_name || name).prop("selected", name === this.company).appendTo($select.find("select"));
        }
        $select.find("select").on("change", (event) => { this.company = event.target.value || null; this.refresh(); });
        this.$root.find(".qorg-home-company-slot").append($select);
    }

    render_v2_sections(config) {
        const sections = config.sections || {};
        const blocks = [];
        if (sections.attention) blocks.push(this.attention_section(config.attention || {}));
        if (sections.quick_actions) blocks.push(this.action_section(__("Quick actions"), __("Create common records without searching the menus."), config.quick_actions || [], "create"));
        if (sections.open_items) blocks.push(this.action_section(__("Open items"), __("Continue with permitted pages, reports, and lists."), config.open_items || [], "open"));
        if (!blocks.length) return;
        const $area = $("<div class='qorg-home-v2-grid'></div>");
        blocks.forEach((block) => $area.append(block));
        this.$root.append($area);
    }

    attention_section(attention) {
        const items = Array.isArray(attention.items) ? attention.items : [];
        const counts = attention.counts || {};
        const chips = [["critical", __("Critical")], ["overdue", __("Overdue")], ["pending", __("Pending")]].filter(([key]) => Number(counts[key] || 0) > 0).map(([key, label]) => `<span class="qorg-home-attention-chip qorg-home-attention-chip--${key}">${frappe.utils.escape_html(label)} ${Number(counts[key])}</span>`).join("");
        const diagnostics = Array.isArray(attention.diagnostics) ? attention.diagnostics : [];
        const degraded = diagnostics.filter((row) => ["error", "restricted", "unknown"].includes(row.status));
        const $section = $(`<section class="qorg-home-panel qorg-home-attention"><div class="qorg-home-panel-heading"><div><h3>${frappe.utils.escape_html(__("Needs your attention"))}</h3><p>${frappe.utils.escape_html(__("Prioritized work and exceptions from your enabled providers."))}</p></div><div class="qorg-home-panel-tools"><span class="qorg-home-count">${Number(attention.total || 0)}</span>${Number(attention.total || 0) > Number(attention.visible || 0) ? `<button type="button" class="btn btn-link qorg-home-view-all">${frappe.utils.escape_html(__("View all"))}</button>` : ""}</div></div><div class="qorg-home-attention-summary">${chips}</div>${degraded.length ? `<div class="qorg-home-provider-notice" role="status">${frappe.utils.escape_html(__("Some attention sources are unavailable or restricted."))}</div>` : ""}<div class="qorg-home-list"></div></section>`);
        const $list = $section.find(".qorg-home-list");
        $section.find(".qorg-home-view-all").on("click", () => this.show_all_attention());
        if (!items.length) { $list.append(this.inline_empty(__("Nothing needs your attention right now."))); return $section; }
        for (const item of items) {
            const severity = ["critical", "overdue", "pending"].includes(item.severity) ? item.severity : "pending";
            const due = item.due_date ? frappe.datetime.str_to_user(item.due_date) : __("No due date");
            const $row = $(`<button type="button" class="qorg-home-list-row qorg-home-list-row--${severity}"><span class="qorg-home-status-dot" aria-hidden="true"></span><span><strong>${frappe.utils.escape_html(item.label || __("Assignment"))}</strong><small>${frappe.utils.escape_html([item.provider_label, item.description, due].filter(Boolean).join(" · "))}</small></span></button>`);
            $row.on("click", () => Array.isArray(item.route) && frappe.set_route(...item.route));
            $list.append($row);
        }
        return $section;
    }

    action_section(title, description, items, mode) {
        const $section = $(`<section class="qorg-home-panel"><div class="qorg-home-panel-heading"><div><h3>${frappe.utils.escape_html(title)}</h3><p>${frappe.utils.escape_html(description)}</p></div></div><div class="qorg-home-action-grid"></div></section>`);
        const $grid = $section.find(".qorg-home-action-grid");
        if (!items.length) { $grid.replaceWith(this.inline_empty(__("No items are configured for this section."))); return $section; }
        for (const item of items) {
            const label = frappe.utils.escape_html(item.label || item.doctype || item.reference || __("Open"));
            const icon = item.icon || (mode === "create" ? "add" : "folder-open");
            const $button = $(`<button type="button" class="qorg-home-action"><span aria-hidden="true">${frappe.utils.icon(icon, "sm")}</span><span>${label}</span></button>`);
            $button.on("click", () => mode === "create" ? this.create_item(item) : this.open_item(item));
            $grid.append($button);
        }
        return $section;
    }

    inline_empty(message) {
        return $(`<p class="qorg-home-inline-empty">${frappe.utils.escape_html(message)}</p>`);
    }

    create_item(item) {
        if (item.doctype) frappe.new_doc(item.doctype);
    }

    open_item(item) {
        if (item.resource_type === "page") frappe.set_route(item.reference);
        else if (item.resource_type === "report" && item.report_type === "Report Builder") frappe.set_route("List", item.ref_doctype, "Report", item.reference);
        else if (item.resource_type === "report") frappe.set_route("query-report", item.reference);
        else if (item.resource_type === "doctype") frappe.set_route(item.is_single ? "Form" : "List", item.reference);
    }

    async show_all_attention() {
        const response = await frappe.call({ method: "qorg.qorg.experience.api.get_attention_items", args: { company: this.company } });
        const payload = response.message || {};
        const items = payload.all_items || payload.items || [];
        const dialog = new frappe.ui.Dialog({ title: __("All attention items"), size: "large", fields: [{ fieldtype: "HTML", fieldname: "items_html" }], primary_action_label: __("Close"), primary_action() { dialog.hide(); } });
        const rows = items.length ? items.map((item, index) => `<button type="button" class="qorg-attention-dialog-row" data-index="${index}"><span class="qorg-home-status-dot"></span><span><strong>${frappe.utils.escape_html(item.label || "")}</strong><small>${frappe.utils.escape_html(item.provider_label || "")}${item.description ? ` · ${frappe.utils.escape_html(item.description)}` : ""}</small></span></button>`).join("") : `<div class="text-muted">${frappe.utils.escape_html(__("Nothing needs your attention right now."))}</div>`;
        dialog.fields_dict.items_html.$wrapper.html(`<div class="qorg-attention-dialog-list">${rows}</div>`);
        dialog.fields_dict.items_html.$wrapper.find(".qorg-attention-dialog-row").on("click", (event) => { const item = items[Number(event.currentTarget.dataset.index)]; if (item?.route) frappe.set_route(...item.route); dialog.hide(); });
        dialog.show();
    }

    render_role_snapshot(cards) {
        if (!Array.isArray(cards) || !cards.length) return;
        const $section = $(`<section class="qorg-home-section qorg-home-snapshot"><div class="qorg-home-section-heading"><div><h3>${frappe.utils.escape_html(__("Role snapshot"))}</h3><p>${frappe.utils.escape_html(__("A concise view of open work by your prioritized modules."))}</p></div></div><div class="qorg-home-snapshot-grid"></div></section>`);
        const $grid = $section.find(".qorg-home-snapshot-grid");
        for (const card of cards) {
            const badges = [["critical", __("Critical")], ["overdue", __("Overdue")], ["pending", __("Pending")]].filter(([key]) => Number(card[key] || 0) > 0).map(([key, label]) => `<span class="qorg-home-mini-status qorg-home-mini-status--${key}">${Number(card[key])} ${frappe.utils.escape_html(label)}</span>`).join("");
            const $card = $(`<button type="button" class="qorg-home-snapshot-card"><span class="qorg-home-snapshot-value">${Number(card.value || 0)}</span><strong>${frappe.utils.escape_html(card.label || card.key)}</strong><span class="qorg-home-snapshot-statuses">${badges}</span></button>`);
            $card.on("click", () => card.workspace && frappe.set_route("workspace", frappe.router.slug(card.workspace)));
            $grid.append($card);
        }
        this.$root.find(".qorg-home-section").first().after($section);
    }

    module_card(module, counter = {}) {
        const label = frappe.utils.escape_html(module.label || module.key || __("Module"));
        const workspace = frappe.utils.escape_html(module.workspace || __("Workspace"));
        const icon = this.icon_for(module.key);
        const $card = $(`
            <button type="button" class="qorg-home-module-card" data-module-key="${frappe.utils.escape_html(module.key || "")}">
                <span class="qorg-home-module-icon" aria-hidden="true">${frappe.utils.icon(icon, "md")}</span>
                <span class="qorg-home-module-copy">
                    <strong>${label}</strong>
                    <small>${workspace}</small>
                </span>
                ${this.module_counter(counter)}
                <span class="qorg-home-module-arrow" aria-hidden="true">${frappe.utils.icon("right", "sm")}</span>
            </button>
        `);
        $card.on("click", () => this.open_module(module));
        return $card;
    }

    module_counter(counter) {
        if (!counter || !Number(counter.total || 0)) return "";
        const counts = counter.counts || {};
        const severity = Number(counts.critical || 0) ? "critical" : (Number(counts.overdue || 0) ? "overdue" : "pending");
        return `<span class="qorg-home-module-count qorg-home-module-count--${severity}" aria-label="${frappe.utils.escape_html(__("Open items"))}: ${Number(counter.total)}">${Number(counter.total)}</span>`;
    }

    open_module(module) {
        if (module.workspace) {
            frappe.set_route("workspace", frappe.router.slug(module.workspace));
            return;
        }
    }

    empty_state() {
        return $(`
            <div class="qorg-home-empty">
                <span aria-hidden="true">${frappe.utils.icon("grid", "lg")}</span>
                <h4>${frappe.utils.escape_html(__("No modules are available"))}</h4>
                <p>${frappe.utils.escape_html(__("Your profile has no permitted modules. Contact your system administrator if this is unexpected."))}</p>
            </div>
        `);
    }

    render_standard_fallback() {
        this.$root.attr("aria-busy", "false").html(`
            <div class="qorg-home-fallback">
                <span aria-hidden="true">${frappe.utils.icon("home", "xl")}</span>
                <h2>${frappe.utils.escape_html(__("Enhanced Experience is not enabled"))}</h2>
                <p>${frappe.utils.escape_html(__("The standard workspace remains available."))}</p>
                <button type="button" class="btn btn-primary">${frappe.utils.escape_html(__("Open Management Overview"))}</button>
            </div>
        `);
        this.$root.find("button").on("click", () => frappe.set_route("workspace", "management-overview"));
    }

    render_error(error) {
        console.error("Organization Overview failed to load", error);
        this.$root.attr("aria-busy", "false").html(`
            <div class="qorg-home-fallback qorg-home-fallback--error">
                <span aria-hidden="true">${frappe.utils.icon("warning", "xl")}</span>
                <h2>${frappe.utils.escape_html(__("Organization Overview could not be loaded"))}</h2>
                <p>${frappe.utils.escape_html(__("You can retry or continue to the standard workspace."))}</p>
                <div class="qorg-home-fallback-actions">
                    <button type="button" class="btn btn-primary qorg-home-retry">${frappe.utils.escape_html(__("Retry"))}</button>
                    <button type="button" class="btn btn-default qorg-home-standard">${frappe.utils.escape_html(__("Open Management Overview"))}</button>
                </div>
            </div>
        `);
        this.$root.find(".qorg-home-retry").on("click", () => this.refresh());
        this.$root.find(".qorg-home-standard").on("click", () => frappe.set_route("workspace", "management-overview"));
    }

    greeting() {
        const hour = new Date().getHours();
        if (hour < 12) return __("Good morning");
        if (hour < 18) return __("Good afternoon");
        return __("Good evening");
    }

    icon_for(key) {
        return ({
            management: "organization",
            finance: "accounting",
            people: "users",
            projects: "project",
            procurement: "shopping-cart",
            inventory: "stock",
            governance: "file",
            travel: "vehicle",
            administration: "setting-gear",
        })[key] || "folder-normal";
    }
}
