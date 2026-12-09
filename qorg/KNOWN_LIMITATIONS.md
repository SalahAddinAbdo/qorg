# Known limitations
- Automated acceptance is only evidence after execution on the target Staging site.
- Journey registry validation proves definition availability, not historical relationship accuracy.
- Browser, visual, RTL/LTR, permissions across representative users, print/PDF, accessibility and performance remain manual gates.
- The runner assumes bench directory invocation and site `erpq.erpq.net` unless SITE is overridden.
- This checkpoint is not Production Accepted.

### v3.6 runtime gates
- New DocTypes require bench migrate.
- No managed definitions are auto-created; the existing code registry remains the fallback.
- Profile override selection requires representative Staging validation before broad activation.

### v3.7 runtime gates
- New delivery DocTypes require migrate.
- `Sent` is only assigned after Email Queue reports sent; worker and SMTP behavior require Staging validation.
- External email addresses are intentionally not supported because each brief must be built under an enabled application's User permissions.

### v3.8 runtime gates
- Widget Definition and Widget Profile Row require migrate.
- Built-in definitions remain the safe fallback if no managed widget records exist.
- Profile rows are modeled in v3.8; end-to-end ordering/hiding through effective profile resolution requires Staging validation before activation.
- Client rendering of stale and restricted visual states is scheduled for the Mobile/Portal experience closure tranche.

### v3.9 runtime gates
- Mobile action discovery depends on the native Frappe v16 form-action DOM and must be tested with Save, Submit and representative workflow actions.
- Web Form steps activate only for three or more visible field-bearing sections and require runtime testing against standard and custom Web Forms.
- If native selectors are unavailable, both adapters leave the original interface untouched.

### v4.0 runtime gates
- Canonical login sources require bench build before browser validation.
- Run the cleanup script once after overlay and before build so obsolete application-owned files are removed from the repository working tree.
- Login, forgot password, LDAP/SSO and MFA flows must pass visual and functional regression before Production acceptance.
- `qorg_theme_runtime.css/js` remains the documented legacy shell compatibility owner; deeper rule deletion requires Staging computed-style evidence.

### v4.1 translation audit findings
- The audit identified 7,704 Arabic-coverage candidates from 7,803 extracted messages; this is a remediation backlog, not a completed Arabic translation catalog.
- Metadata extraction intentionally favors recall. Technical descriptions and administrator-only labels may require classification before translation.
- Raw visible-string detection is heuristic and identified 22 candidates requiring manual review.

### v4.1.1 remaining translation backlog
- 7,530 audit candidates remain after the first priority tranche, including broad metadata, administrator-facing descriptions, technical/internal strings and additional domain messages.
- Zero raw visible candidates remain under the v4.1.1 classifier; 32 dynamic Python translation-key uses still require contextual review.

### v4.1.2 remaining translation backlog
- 7,374 audit candidates remain. The next tranche should classify and translate domain DocType metadata and server validation messages by module rather than bulk-translating technical metadata.

### v4.1.3 remaining metadata backlog
- 7,114 overall audit candidates remain. High-frequency shared metadata is translated; the remaining DocType backlog must be completed module by module, especially long descriptions and domain-specific validation text.
- This tranche changes only Arabic catalog entries and audit/test artifacts; it does not rename DocTypes, fields or database schema.

### v4.1.4 remaining translation backlog
- 6,889 overall audit candidates remain. High-priority projects, results and funding terms are translated, but long report descriptions and lower-frequency domain messages still require review.
- The next recommended domain tranche is Procurement and Supplier Management.
