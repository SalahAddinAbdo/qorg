(() => {
  const state = new WeakMap();

  function employeeColumn() {
    return {
      label: __("Assigned Employee"),
      fieldname: "qorg_employee",
      width: 2,
      render(row) {
        const profile = row.qorg_employee;
        if (!profile) return `<span class="text-ink-gray-5">${__("Unassigned")}</span>`;
        const label = frappe.utils.escape_html(profile.employee_name || profile.name);
        const avatar = frappe.ui.avatar_group.html({ avatars: [{ label, image: profile.image }], max: 1, size: "sm" });
        return `<span class="flex items-center">${avatar}<span class="ms-2 truncate">${label}</span></span>`;
      },
    };
  }

  async function enrich(rows) {
    if (!rows?.length || !frappe.model.can_read("Employee")) return rows || [];
    const profiles = await frappe.xcall("qorg.qorg.project_management.insights_api.get_task_employee_profiles", { task_names: rows.map((row) => row.name) });
    return rows.map((row) => ({ ...row, qorg_employee: profiles?.[row.name] || null }));
  }

  function installFilter(frm, list, local) {
    const actions = list.wrapper.find(".embedded-list-header-actions");
    if (!actions.length || actions.find(".qorg-task-employee-filter").length) return;
    const holder = $('<div class="qorg-task-employee-filter min-w-48"></div>').prependTo(actions);
    const control = frappe.ui.form.make_control({
      parent: holder[0], render_input: true,
      df: {
        fieldtype: "Link", options: "Employee", placeholder: __("Assigned Employee"),
        get_query: () => ({ query: "qorg.qorg.project_management.insights_api.search_project_assignees", filters: { project: frm.doc.name } }),
        onchange: () => { local.employee = control.get_value() || ""; list.start = 0; list.refresh(); },
      },
    });
    control.refresh();
  }

  async function renderWithExtension(frm, event) {
    if (!event) return;
    await frappe.require("embedded_list.bundle.js");
    const Base = frappe.ui.EmbeddedList;
    const local = { employee: "" };
    let created;
    frappe.ui.EmbeddedList = class QOrgProjectTaskList extends Base {
      constructor(options) {
        if (options?.wrapper?.is?.(frm.fields_dict.tasks_html.$wrapper)) {
          const originalGetPage = options.get_page;
          options.columns = [...(options.columns || [])];
          const assignedIndex = options.columns.findIndex((column) => column.label === __("Assigned To"));
          options.columns.splice(assignedIndex >= 0 ? assignedIndex : options.columns.length, 0, employeeColumn());
          options.get_page = async (args) => {
            let rows;
            if (local.employee) {
              const result = await frappe.xcall("qorg.qorg.project_management.insights_api.get_project_task_rows", {
                project: frm.doc.name, assigned_to: local.employee, start: args.start || 0,
                page_length: args.page_length || 50, txt: args.txt || "", ...(frm.tasks_sort || {}),
              });
              rows = result?.rows || [];
            } else {
              rows = await originalGetPage(args);
            }
            return enrich(rows);
          };
        }
        super(options);
        created = this;
      }
    };
    try {
      await event(frm);
    } finally {
      frappe.ui.EmbeddedList = Base;
    }
    const list = created || (await frm.tasks_list);
    if (list) installFilter(frm, list, local);
    state.set(frm, { list, local });
    return list;
  }
  renderWithExtension.__qorg_wrapped = true;

  frappe.ui.form.on("Project", {
    setup(frm) {
      const current = frm.events.render_tasks;
      if (current && !current.__qorg_wrapped) {
        const base = current;
        frm.events.render_tasks = async function qorgRenderTasks(target) {
          return renderWithExtension(target, base);
        };
        frm.events.render_tasks.__qorg_wrapped = true;
      }
    },
  });
})();
