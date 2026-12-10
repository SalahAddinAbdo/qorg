(() => {
  "use strict";

  const ID = "qorg-workspace-presentation";
  const NON_WORKSPACE_ROUTES = new Set([
    "Form", "List", "query-report", "Report", "Tree", "Calendar", "Kanban"
  ]);
  let token = 0;

  const esc = (value) => frappe.utils.escape_html(String(value ?? ""));
  const cleanup = () => document.getElementById(ID)?.remove();

  function get_workspace_key() {
    const route = frappe.get_route?.() || [];
    if (route[0] === "Workspaces") return route[1] || null;
    if (NON_WORKSPACE_ROUTES.has(route[0])) return null;
    return route[0] || null;
  }

  function workspace_route(workspace) {
    frappe.set_route("Workspaces", workspace);
  }

  function open_action(button) {
    const type = button.dataset.type;
    const reference = button.dataset.reference;
    if (type === "New Document") frappe.new_doc(reference);
    else if (type === "Open List") frappe.set_route("List", reference);
    else if (type === "Open Report") frappe.set_route("query-report", reference);
    else if (type === "Open Page") frappe.set_route(reference);
    else if (type === "Open Workspace") workspace_route(reference);
    else if (type === "Advanced Route" && button.dataset.route.startsWith("/desk/")) {
      window.location.assign(button.dataset.route);
    }
  }

  function open_metric(button) {
    const mode = button.dataset.mode;
    if (mode === "No Action") return;
    const reference = button.dataset.reference;
    if (mode === "Open Filtered List") {
      try {
        frappe.route_options = JSON.parse(button.dataset.filters || "{}");
      } catch {
        frappe.route_options = {};
      }
      frappe.set_route("List", reference);
    } else if (mode === "Open Report") frappe.set_route("query-report", reference);
    else if (mode === "Open Workspace") workspace_route(reference);
  }

  function active_workspace_root() {
    return document.querySelector(
      ".page-container:not(.hide) .layout-main-section, " +
      ".page-container:not(.hide) .page-content"
    );
  }

  async function render() {
    const mine = ++token;
    cleanup();
    const workspace_key = get_workspace_key();
    if (!workspace_key) return;

    const root = active_workspace_root();
    if (!root) return;

    const response = await frappe.call({
      method: "qorg.qorg.experience.workspace_presentation.get_workspace_presentation",
      args: { route_key: workspace_key }
    }).catch(() => null);

    if (mine !== token || !response?.message) return;
    const data = response.message;
    const icon = frappe.utils.icon(data.icon || "folder-normal", "lg");

    const buttons = (data.actions || []).map((action) => `
      <button type="button" class="qorg-wp-action"
        data-style="${esc((action.style || "Secondary").toLowerCase())}"
        data-type="${esc(action.action_type)}"
        data-reference="${esc(action.reference || "")}"
        data-route="${esc(action.route || "")}">
        ${action.icon ? frappe.utils.icon(action.icon, "sm") : ""}
        <span>${esc(action.label)}</span>
      </button>`).join("");

    const metrics = (data.metrics || []).map((metric) => `
      <button type="button" class="qorg-wp-metric"
        data-mode="${esc(metric.click_action || "Open Filtered List")}"
        data-reference="${esc(metric.click_reference || metric.doctype_name)}"
        data-filters='${esc(JSON.stringify(metric.filters || {}))}'
        style="--qorg-wp-card-1:${esc(metric.light_colors?.[0] || data.primary_color)};
          --qorg-wp-card-2:${esc(metric.light_colors?.[1] || data.secondary_color)};
          --qorg-wp-card-dark-1:${esc(metric.dark_colors?.[0] || data.primary_color)};
          --qorg-wp-card-dark-2:${esc(metric.dark_colors?.[1] || data.secondary_color)}">
        ${metric.icon ? `<span class="qorg-wp-metric-icon">${frappe.utils.icon(metric.icon, "sm")}</span>` : ""}
        <strong>${Number(metric.value) || 0}</strong><span>${esc(metric.label)}</span>
      </button>`).join("");

    root.insertAdjacentHTML("afterbegin", `
      <section id="${ID}" class="qorg-wp"
        data-style="${esc((data.header_style || "Gradient").toLowerCase())}"
        style="--qorg-wp-primary:${esc(data.primary_color)};
          --qorg-wp-secondary:${esc(data.secondary_color)};
          --qorg-wp-button-radius:${Number(data.button_radius) || 6}px;
          --qorg-wp-button-height:${Number(data.button_height) || 32}px;
          --qorg-wp-card-radius:${Number(data.card_radius) || 10}px;
          --qorg-wp-hover-lift:${Number(data.hover_lift) || 2}px;
          --qorg-wp-columns:${Number(data.metric_columns) || 4}">
        <header class="qorg-wp-header">
          <div class="qorg-wp-identity"><span class="qorg-wp-icon">${icon}</span>
            <div><h1>${esc(data.title)}</h1>${data.subtitle ? `<p>${esc(data.subtitle)}</p>` : ""}</div>
          </div>
          <div class="qorg-wp-actions">${buttons}</div>
        </header>
        ${metrics ? `<div class="qorg-wp-metrics">${metrics}</div>` : ""}
      </section>`);

    document.querySelectorAll(`#${ID} .qorg-wp-action`)
      .forEach((button) => button.addEventListener("click", () => open_action(button)));
    document.querySelectorAll(`#${ID} .qorg-wp-metric`)
      .forEach((button) => button.addEventListener("click", () => open_metric(button)));
  }

  const schedule_render = () => requestAnimationFrame(() => requestAnimationFrame(render));
  frappe.router?.on?.("change", schedule_render);
  frappe.after_ajax?.(() => {
    if (!document.getElementById(ID)) schedule_render();
  });
  schedule_render();
})();
