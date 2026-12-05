function bva_toggle_account_controls(report) {
    const show = Number(report.get_filter_value("show_account_column") || 0) === 1;
    const details = report.get_filter("show_account_details");
    if (details && details.$wrapper) details.$wrapper.toggle(show);
    if (!show && Number(report.get_filter_value("show_account_details") || 0) === 1) {
        report.set_filter_value("show_account_details", 0);
    }
}

function bva_resize_table(report) {
    window.requestAnimationFrame(() => {
        const wrapper = report && report.$report ? report.$report[0] : document.querySelector(".query-report");
        if (!wrapper) return;
        const scrollable = wrapper.querySelector(".datatable .dt-scrollable");
        if (!scrollable) return;
        const top = scrollable.getBoundingClientRect().top;
        const reservedBottom = 96;
        const available = Math.max(360, Math.floor(window.innerHeight - top - reservedBottom));
        scrollable.style.height = `${available}px`;
        scrollable.style.maxHeight = `${available}px`;
    });
}

frappe.query_reports["Budget Versus Actual"] = {
    tree: true,
    name_field: "budget_line_node",
    parent_field: "parent",
    initial_depth: 2,

    filters: [
        {
            fieldname: "view_mode",
            label: __("View"),
            fieldtype: "Select",
            options: "Original Account Detail\nPeriod & Commitments",
            default: "Original Account Detail",
            reqd: 1,
            on_change() {
                const report = frappe.query_report;
                report.set_filter_value("budget_period", "");
                report.set_filter_value("accounts", []);
                report.set_filter_value("show_account_column", 0);
                report.set_filter_value("show_account_details", 0);
                bva_toggle_account_controls(report);
                report.refresh();
            }
        },
        {
            fieldname: "company",
            label: __("Company"),
            fieldtype: "Link",
            options: "Company",
            default: frappe.defaults.get_default("company"),
            reqd: 1,
            on_change() {
                const report = frappe.query_report;
                report.set_filter_value("project", "");
                report.set_filter_value("budget_lines", []);
                report.set_filter_value("budget_period", "");
                report.set_filter_value("accounts", []);
                report.refresh();
            }
        },
        { fieldname: "from_date", label: __("From Date"), fieldtype: "Date", depends_on: "eval:doc.view_mode==='Original Account Detail'", on_change() { frappe.query_report.refresh(); } },
        { fieldname: "to_date", label: __("To Date"), fieldtype: "Date", depends_on: "eval:doc.view_mode==='Original Account Detail'", on_change() { frappe.query_report.refresh(); } },
        {
            fieldname: "project",
            label: __("Project"),
            fieldtype: "Link",
            options: "Project",
            get_query() {
                const company = frappe.query_report.get_filter_value("company");
                return { filters: company ? { company } : {} };
            },
            on_change() {
                const report = frappe.query_report;
                report.set_filter_value("budget_lines", []);
                report.refresh();
            }
        },
        {
            fieldname: "budget_lines",
            label: __("Budget Lines"),
            fieldtype: "MultiSelectList",
            depends_on: "eval:doc.project",
            get_data(txt) {
                const project = frappe.query_report.get_filter_value("project");
                if (!project) return [];
                return frappe.db.get_link_options("Budget Line", txt, { project });
            },
            on_change() { frappe.query_report.refresh(); }
        },
        {
            fieldname: "tree_level",
            label: __("Tree Level"),
            fieldtype: "Select",
            options: "All\n1\n2\n3\n4\n5\n6",
            default: "2",
            on_change() { frappe.query_report.refresh(); }
        },
        {
            fieldname: "budget_period",
            label: __("Budget Period"),
            fieldtype: "Link",
            options: "Budget Period",
            depends_on: "eval:doc.view_mode==='Period & Commitments'",
            get_query() {
                const company = frappe.query_report.get_filter_value("company");
                return { filters: company ? { company } : {} };
            },
            on_change() { frappe.query_report.refresh(); }
        },
        {
            fieldname: "accounts",
            label: __("Accounts (Optional Additional Scope)"),
            fieldtype: "MultiSelectList",
            depends_on: "eval:doc.view_mode==='Original Account Detail'",
            get_data(txt) {
                const company = frappe.query_report.get_filter_value("company");
                const filters = { disabled: 0 };
                if (company) filters.company = company;
                return frappe.db.get_link_options("Account", txt, filters);
            },
            on_change() { frappe.query_report.refresh(); }
        },
        { fieldname: "under_utilized_threshold", label: __("Under-Utilized Below %"), fieldtype: "Float", default: 70, depends_on: "eval:doc.view_mode==='Original Account Detail'", on_change() { frappe.query_report.refresh(); } },
        { fieldname: "over_budget_only", label: __("Over Budget Only"), fieldtype: "Check", default: 0, depends_on: "eval:doc.view_mode==='Original Account Detail'", on_change() { frappe.query_report.refresh(); } },
        { fieldname: "under_utilized_only", label: __("Under-Utilized Only"), fieldtype: "Check", default: 0, depends_on: "eval:doc.view_mode==='Original Account Detail'", on_change() { frappe.query_report.refresh(); } },
        {
            fieldname: "show_account_column",
            label: __("Show Account Column"),
            fieldtype: "Check",
            default: 0,
            depends_on: "eval:doc.view_mode==='Original Account Detail'",
            on_change() {
                const report = frappe.query_report;
                bva_toggle_account_controls(report);
                report.refresh();
            }
        },
        {
            fieldname: "show_account_details",
            label: __("Show Account Details"),
            fieldtype: "Check",
            default: 0,
            depends_on: "eval:doc.view_mode==='Original Account Detail' && doc.show_account_column",
            on_change() { frappe.query_report.refresh(); }
        }
    ],

    formatter(value, row, column, data, default_formatter) {
        value = default_formatter(value, row, column, data);
        if (!data) return value;
        if (column.fieldname === "budget_line_node") {
            if (data.is_account_row) return "";
            const code = frappe.utils.escape_html(data.budget_line_code || data.budget_line_node || "");
            const padding = Number(data.indent || 0) * 8;
            const weight = Number(data.has_children || 0) === 1 ? 700 : 500;
            return `<span class="qorg-budget-tree-cell" style="display:block;padding-inline-start:${padding}px;font-weight:${weight};white-space:normal">${code}</span>`;
        }
        if (data.is_account_row && column.fieldname === "budget_line") return "";
        if (column.fieldname === "variance" || column.fieldname === "available_amount") {
            const amount = Number(data[column.fieldname] || 0);
            const color = amount < 0 ? "#c62828" : amount > 0 ? "#2e7d32" : "#555";
            return `<span style="color:${color};font-weight:600">${value}</span>`;
        }
        if (column.fieldname === "performance_status") {
            const colors = { "Over Budget": "red", "Unbudgeted Expense": "red", "Under Utilized": "orange", "Fully Utilized": "blue", "Within Budget": "green", "Warning": "orange", "Healthy": "green", "Review Required": "gray", "Eligible Expense Account": "gray", "Eligible Asset Account": "blue" };
            return `<span class="indicator-pill ${colors[data.performance_status] || "gray"}">${value || data.performance_status || ""}</span>`;
        }
        return value;
    },

    onload(report) {
        bva_toggle_account_controls(report);
        bva_resize_table(report);
        if (!report.__qorg_budget_resize_bound) {
            report.__qorg_budget_resize_bound = true;
            report.__qorg_budget_resize_handler = () => bva_resize_table(report);
            window.addEventListener("resize", report.__qorg_budget_resize_handler, { passive: true });
        }
        report.page.add_inner_button(__("Reset Filters"), () => {
            report.set_filter_value("project", "");
            report.set_filter_value("budget_lines", []);
            report.set_filter_value("budget_period", "");
            report.set_filter_value("tree_level", "2");
            report.set_filter_value("from_date", "");
            report.set_filter_value("to_date", "");
            report.set_filter_value("accounts", []);
            report.set_filter_value("under_utilized_threshold", 70);
            report.set_filter_value("over_budget_only", 0);
            report.set_filter_value("under_utilized_only", 0);
            report.set_filter_value("show_account_column", 0);
            report.set_filter_value("show_account_details", 0);
            bva_toggle_account_controls(report);
            report.refresh();
        });
    },

    after_refresh(report) {
        bva_toggle_account_controls(report);
        bva_resize_table(report);
    }
};

// Q Org KPI card refinement. Column freezing is native through sticky: true.
;(function qorg_kpi_card_refinement(){
 const STYLE_ID="qfap-kpi-card-refinement-v282";
 if(document.getElementById(STYLE_ID)) return;
 const style=document.createElement("style");
 style.id=STYLE_ID;
 style.textContent=`
  .query-report .report-summary{display:flex!important;gap:10px!important;align-items:stretch!important;flex-wrap:wrap!important;overflow:visible!important;padding:6px 0 12px!important}
  .query-report .report-summary .summary-item,.query-report [class*="kpi-card"],.query-report .qfap-kpi-card{height:auto!important;min-height:72px!important;overflow:visible!important;padding:11px 14px!important;display:flex!important;flex-direction:column!important;justify-content:center!important}
  .query-report .report-summary .summary-item .summary-label,.query-report .report-summary .summary-item .text-muted,.query-report [class*="kpi-card"] .label{height:auto!important;max-height:none!important;overflow:visible!important;white-space:normal!important;line-height:1.35!important;padding:0 0 4px!important}
  .query-report .report-summary .summary-item .summary-value,.query-report [class*="kpi-card"] .value{line-height:1.25!important;overflow:visible!important}
 `;
 document.head.appendChild(style);
})();


// Q Org Link title display v2.8.4.
;(function qorg_link_title_display(){
 const config=frappe.query_reports["Budget Versus Actual"];
 if(!config||config.__qorg_link_titles_wrapped) return;
 const original=config.formatter;
 config.formatter=function(value,row,column,data,default_formatter){
  let rendered=original?original.call(this,value,row,column,data,default_formatter):default_formatter(value,row,column,data);
  if(data&&column&&column.fieldtype==="Link"&&column.fieldname){
   const title=data[column.fieldname+"__title"];
   if(title&&String(title)!==String(value||"")){
    rendered+=`<span class="qfap-link-title"><span class="qfap-link-title-separator" aria-hidden="true">&nbsp;-&nbsp;</span>${frappe.utils.escape_html(String(title))}</span>`;
   }
  }
  return rendered;
 };
 config.__qorg_link_titles_wrapped=true;
})();

;(function qorg_link_title_style(){
 const id="qfap-link-title-style-v284";if(document.getElementById(id))return;
 const s=document.createElement("style");s.id=id;s.textContent=`.query-report .qfap-link-title{display:inline;color:var(--text-muted,#6b7280);font-size:11px;line-height:1.25;white-space:normal}.query-report .qfap-link-title-separator{color:var(--text-muted,#6b7280)}`;document.head.appendChild(s);
})();

;(function qorg_bva_period_extension(){
 const config=frappe.query_reports["Budget Versus Actual"];
 const base=config.formatter;
 config.formatter=function(value,row,column,data,df){
  const rendered=base?base.call(this,value,row,column,data,df):df(value,row,column,data);
  if(data&&column&&column.fieldname==="performance_status"&&frappe.query_report.get_filter_value("view_mode")==="Period & Commitments"){
   const color=data.performance_status==="Over Budget"?"red":data.performance_status==="Warning"?"orange":data.performance_status==="Healthy"?"green":"gray";
   return `<span class="indicator-pill ${color}">${frappe.utils.escape_html(String(value||""))}</span>`;
  }
  return rendered;
 };
})();

;(function qorg_budget_tree_style(){
 const id="qorg-budget-tree-style-v162";if(document.getElementById(id))return;
 const s=document.createElement("style");s.id=id;s.textContent=`
 .query-report .qorg-budget-tree-cell{min-height:20px;line-height:1.35}
 .query-report .datatable .dt-scrollable{min-height:360px}
 .query-report .dt-cell--col-0 .dt-cell__content{overflow:visible!important}
 @media (max-width:767px){.query-report .datatable .dt-scrollable{min-height:300px}}
 `;document.head.appendChild(s);
})();
