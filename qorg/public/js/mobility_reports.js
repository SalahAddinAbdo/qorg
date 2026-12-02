(() => {
 const REPORTS=new Set(["Time Balance","Time Review","Time Actions","Travel Review","Travel Finance","Travel Settlement","Travel Follow-up","Vehicle Moves","Vehicle Usage","Driver Rating","Fleet Actions"]);
 $(document).on("page-change",() => setTimeout(enhance,0));
 function enhance(){const report=frappe.query_report;if(!report||!REPORTS.has(report.report_name))return;const root=report.page&&report.page.wrapper;if(!root)return;root.setAttribute("data-qorg-mobility-report","1");if(!report.__qorg_reset){report.__qorg_reset=true;report.page.add_inner_button(__("Reset Filters"),()=>{(report.filters||[]).forEach(f=>f.set_input(f.df.default||""));report.refresh();});}requestAnimationFrame(()=>{const first=root.querySelector(".datatable .dt-row .dt-cell:nth-child(1)");if(first)root.style.setProperty("--qorg-report-first-column-width",`${first.getBoundingClientRect().width}px`);});}
})();
