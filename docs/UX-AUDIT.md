# Resolve UX audit

**Scope:** The synthetic demo’s incident workflow in a production build, captured in local Chromium at 1440 × 900 and 390 × 844. The cloud browser could not reach the isolated preview, so the screenshots and interactions came from the application's browser acceptance runner. No customer data or public deployment was involved.

**Verdict:** The queue-to-evidence flow is usable at both tested widths. The workbench keeps the original ticket visible, makes sources inspectable, and does not imply that an investigation has fixed the incident.

| Step | Health | Screenshot evidence |
| --- | --- | --- |
| 1. Enter the sample workspace | Good. The sign-in form has visible field labels; the separate sample action explains that it uses synthetic data and needs no account. | `01-sign-in.png` |
| 2. Triage and open a ticket | Good. The active queue row has a distinct mark and tinted background; severity and state use written labels as well as color. Symptoms, status and assignee are visible together. | `02-ticket-queue.png` |
| 3. Find and inspect evidence | Good. Finding and suggested checks are distinct from source excerpts; the citation exposes the source title and a full-source link. The retrieval score explicitly isn't a probability of correctness. | `03-cited-diagnosis.png` |
| 4. Review or rerun after new context, then resolve | Good. The first pass made the finding disappear after a note. The corrected build keeps the evidence and shows “New notes since this investigation” with a rerun prompt. The rerun clears the warning; status, note and current evidence survive reload. | `04a-stale-evidence.png`, `04-resolution.png` |
| 5. Investigate an unsupported issue | Good. The barcode scanner example says “Insufficient evidence,” cites nothing and suggests no unsupported fix. The corrected screen also links to the knowledge base via Review sources. | `05-abstention.png` |
| 6. Reopen a ticket on mobile | Good at 390 px. Queue → detail → back → same ticket passed; the phone-width detail did not overflow horizontally. The original context precedes the primary action, and the top-bar controls were enlarged for touch. | `06-mobile-ticket.png` |

**Remaining checks:** Validate with actual screen readers and a physical touch device. Test keyboard-only navigation and focus restoration throughout, high text zoom and unusually long source titles, and check small secondary targets inside the ticket and account panels. This audit does not establish WCAG conformance.

**Reproduce screenshots:** Build the frontend, then run `RESOLVE_E2E_SCREENSHOTS=./resolve-review python tests/e2e.py` from the project root with the test dependencies and Chromium installed. The runner uses a disposable workspace.
