(() => {
  const installed = new WeakSet();
  const timers = new WeakMap();
  async function enrich(rows) {
    if (!rows.length) return rows;
    const profiles = await frappe.xcall("qorg.qorg.project_management.insights_api.get_task_employee_profiles", { task_names: rows.map((row) => row.name) });
    return rows.map((row) => ({ ...row, qorg_employee: profiles?.[row.name] || null }));
  }
  async function resolve_list(frm) {
    if (!frm.tasks_list) return null;
    return typeof frm.tasks_list.then === "function" ? await frm.tasks_list : frm.tasks_list;
  }
  async function install(frm) {
    if (frm.is_new() || !frappe.model.can_read("Employee")) return false;
    const list = await resolve_list(frm);
    if (!list?.wrapper || !Array.isArray(list.columns) || typeof list.get_page !== "function") return false;
    if (installed.has(list)) return true;
    installed.add(list);
    const original_get_page = list.get_page.bind(list);
    let employee = "";
    list.get_page = async (args = {}) => {
      let rows;
      if (employee) {
        const result = await frappe.xcall("qorg.qorg.project_management.insights_api.get_project_task_rows", {
          project: frm.doc.name, assigned_to: employee, start: args.start || 0,
          page_length: args.page_length || 50, txt: args.txt || "", ...(frm.tasks_sort || {}),
        });
        rows = result?.rows || [];
      } else {
        rows = await original_get_page(args);
      }
      return enrich(rows || []);
    };
    if (!list.columns.some((column) => column.fieldname === "qorg_employee")) {
      const column = {
        label: __("Assigned Employee"), fieldname: "qorg_employee", width: 2,
        render: (row) => {
          const profile = row.qorg_employee;
          if (!profile) return `<span class="text-ink-gray-5">${__("Unassigned")}</span>`;
          const label = frappe.utils.escape_html(profile.employee_name || profile.name);
          const avatar = frappe.ui.avatar_group.html({ avatars: [{ label, image: profile.image }], max: 1, size: "sm" });
          return `<span class="flex items-center">${avatar}<span class="ms-2 truncate">${label}</span></span>`;
        },
      };
      const index = list.columns.findIndex((item) => item.label === __("Assigned To"));
      list.columns.splice(index >= 0 ? index : list.columns.length, 0, column);
    }
    const actions = list.wrapper.find(".embedded-list-header-actions");
    if (actions.length && !actions.find(".qorg-task-employee-filter").length) {
      const holder = $('<div class="qorg-task-employee-filter min-w-48"></div>').prependTo(actions);
      const control = frappe.ui.form.make_control({
        parent: holder[0], render_input: true,
        df: { fieldtype: "Link", options: "Employee", placeholder: __("Assigned Employee"),
          get_query: () => ({ query: "qorg.qorg.project_management.insights_api.search_project_assignees", filters: { project: frm.doc.name } }),
          onchange: () => { employee = control.get_value() || ""; list.start = 0; list.refresh(); },
        },
      });
      control.refresh();
    }
    await list.refresh();
    return true;
  }
  function schedule(frm, attempt = 0) {
    clearTimeout(timers.get(frm));
    const timer = setTimeout(async () => {
      try {
        const ready = await install(frm);
        if (!ready && attempt < 12) schedule(frm, attempt + 1);
      } catch (error) {
        console.error("Unable to initialize the project task employee extension", error);
        if (attempt < 3) schedule(frm, attempt + 1);
      }
    }, attempt === 0 ? 0 : Math.min(120 * attempt, 600));
    timers.set(frm, timer);
  }
  frappe.ui.form.on("Project", { setup: schedule, onload_post_render: schedule, refresh: schedule, tasks_tab: schedule });
})();
