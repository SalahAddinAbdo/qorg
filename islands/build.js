import { buildIslands } from "@framework/ui/vite/island";
await buildIslands({
  app: "qorg",
  root: import.meta.dirname,
  entries: {
    "qorg.project_overview": "src/project_overview/index.js",
    "qorg.project_finance": "src/project_finance/index.js",
    "qorg.document_cycles": "src/document_cycles/index.js",
    "qorg.employee_workload": "src/employee_workload/index.js",
  },
  production: process.argv.includes("--production"),
  watch: process.argv.includes("--watch"),
});
