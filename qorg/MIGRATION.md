# Migration
Apply directly over qorg-main87; do not apply prior packages.

After backup and extraction: review FILE_MANIFEST, migrate, build --app qorg, clear cache, restart, and run navigation audit.

Document acceptance matrix:
- Project and Task.
- Material Request, Request for Quotation, Purchase Order, Purchase Receipt, Purchase Invoice.
- Sales Order, Delivery Note, Sales Invoice, Payment Entry.
- Employee, Expense Claim, Leave Application.
- Asset and Stock Entry.
- Contract plus Procurement Process, Funding Agreement, Enterprise Risk, Compliance Obligation, Corrective Action, Investigation Case, Accountability Case, Travel Request, and Travel Report where installed/permitted.
- Draft, saved, submitted, workflow state, and cancelled documents.
- English/Arabic; Light/Dark/System; desktop/tablet/mobile; Administrator and ordinary user.

Expected: one Document context surface, no duplicate buttons/header, no permission leakage, and all native actions/dashboard connections continue to work.

## Journey acceptance
Open an existing Project, verify one Document journey panel, switch each available cycle, confirm stage counts and no data from inaccessible projects. Test standard-only and extended-feature companies.

## Mobile acceptance matrix
Test 360x800, 390x844, 412x915, 844x390, 768x1024, and 1024x768. Verify safe areas, 44px targets, no page-level horizontal overflow, one bottom navigation on Organization Overview, native notifications/user menu retained, dialogs usable with keyboard, and tables/journey rails scroll only within their own containers.

## Login, portal, and print acceptance
Test login, forgot password, signup if enabled, supplier portal, people portal, web forms, `/printview`, browser printing, PDF generation, Arabic RTL, English LTR, Light/Dark where applicable, mobile safe areas, keyboard focus, and authentication failures. Query custom Print Format HTML for legacy browser_print_page_numbering.js or _v2.js URLs after migrate/provisioning; do not delete legacy files until the count is zero.

## Final runtime audit
After migrate/build/clear-cache/restart run:
`bench --site erpq.erpq.net execute qorg.qorg.experience.final_audit.run`
Expected: navigation.ok true, all duplicate_assets arrays empty, legacy_print_formats empty, and ok true. If legacy print formats are returned, rerun managed print-format provisioning and do not delete legacy print assets.

## Metadata acceptance
After migrate run:
`bench --site erpq.erpq.net execute qorg.qorg.experience.metadata_audit.run`
Expected: issues [], missing_link_targets [], ok true.
Then open Employee Signature Configuration and verify automatic creation populates the six mapping fieldnames; disable automatic creation in a staging record and verify valid fieldnames can be entered manually.

## Generic journey runtime acceptance
After normal migrate/build/cache/restart:
1. As System Manager run `bench --site erpq.erpq.net execute qorg.qorg.experience.generic_journeys.get_generic_journey_registry`.
2. Test standard-only and enabled-extension companies.
3. Open representative records from all seven chains.
4. Confirm disabled or missing extension stages are omitted and the standard backbone remains.
5. Confirm an unauthorized user cannot retrieve a journey for an unreadable document.
6. Confirm non-project journeys never show prior stages Completed without actual evidence.

## v2.4 optional runtime diagnostics
`bench --site erpq.erpq.net execute qorg.qorg.experience.domain_process_catalog.run`
Do not deploy this checkpoint if waiting for the single final package.

## v3.3 acceptance runner
From the bench directory, review commands only:
`SITE=erpq.erpq.net bash apps/qorg/qorg/run_experience_staging_acceptance.sh --check`
On Staging after review:
`SITE=erpq.erpq.net bash apps/qorg/qorg/run_experience_staging_acceptance.sh --apply`
Review `staging_acceptance.json` and all manual gates before any production merge.

### v3.6 Journey governance acceptance
Run `bench --site erpq.erpq.net execute qorg.qorg.experience.journey_governance.audit` after migrate. Expected: `ok: true`. Verify invalid cycles are rejected and ordinary users cannot edit governance metadata.

### v3.7 Executive Brief delivery acceptance
After migrate create a disabled Executive Brief Schedule first. Preview it as a restricted and an unrestricted user. Enable only after verifying company scope, timezone, recipient resolution, Email Queue linkage, retry limits and snapshots. Scheduler method: `qorg.qorg.experience.executive_brief_delivery.run_due_schedules`.

### v3.8 Widget Registry acceptance
After migrate inspect `qorg.qorg.experience.widget_registry.get_registry` for `organization-overview`, `executive-brief`, and `form`. Verify restricted users receive no hidden data, empty payloads return `empty`, old cached timestamps return `stale`, and an invalid managed provider method is rejected.

### v3.9 mobile and portal acceptance
No schema migration is introduced by v3.9. After build and cache clear, test at 360x800 and 390x844: new/saved/submittable/workflow forms, secondary actions, keyboard focus, safe areas and rotation. Test Web Forms with 2 sections (no steps) and 3+ sections (steps), required-field blocking, Back/Next and final native submit.

### v4.0 source consolidation acceptance
After overlay run `bash apps/qorg/qorg/source_cleanup_v40.sh apps/qorg/qorg`, review `git status --short`, then build. The script removes exactly four obsolete application files and no framework/core files. Validate login, forgot password, SSO/LDAP/MFA if enabled, standard Select controls, dialogs, tables, Forms, Lists and Reports in Light/Dark and RTL/LTR.

### v4.1 translation audit
No schema migration is introduced. Regenerate the report with `bench --site erpq.erpq.net execute qorg.qorg.experience.translation_audit.run` after overlay if tenant fixtures add translatable metadata. Treat `TRANSLATION_AUDIT_V41.json` as the machine backlog and `TRANSLATION_AUDIT_V41.md` as the review summary.
