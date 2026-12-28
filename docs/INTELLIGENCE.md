# Intelligence guide

Start with **Ticket queue**. Expand **Incident DNA** to see error codes, service names, components, releases, stack frames, changes and failure patterns extracted from the ticket. Structured labels such as `service=checkout` help when a component is unfamiliar. The feature list is based on text, not a network scan.

## What drives a recommendation

1. [Fingerprinting](../backend/intelligence.py) compares title and description token sets using Jaccard overlap. Shared diagnostic codes receive extra weight. Disjoint nonnumeric codes exclude a match. Only the top five above threshold appear. Similarity is a heuristic.
2. Run an investigation. [Retrieval](RAG.md) ranks cited passages. The evidence must pass the usual ambiguity and relevance checks.
3. Use **Record outcome** after trying a suggested check. Enter whether it worked, elapsed effort, environment and first-contact resolution. The Helpful button is separate. Correcting an outcome replaces that ticket and source pair.
4. [Ranking](../backend/rag/pipeline.py) uses a Beta(2,2) prior. The smoothed success rate is `(wins + 2) / (attempts + 4)`. It can adjust a score by at most 8% in either direction. Only sources with steps, the same exact-code count and at least 90% of the leading score can compete. Logs cannot win this tie-break. The ticket being investigated cannot vote for its own recommendation.
5. **Incident timeline** accepts deployments, configuration changes, alerts, confirmed causes and recoveries. Recorded changes in the 24 hours before the first alert or ticket opening appear together. A person confirms the cause. Correlation alone never establishes it.

## Reading the reports

**Patterns** groups tickets by specific error codes or normalized title. A surge requires three or more tickets in seven days and more than twice the average weekly count in the preceding 28 days. The warning appears on Overview and Intelligence when loaded or refreshed. No external notification is sent.

The 7-day estimate divides the past 35 days of reports plus one assumed report by six weeks. The chance of at least one report uses `1 - exp(-rate)`. This is an uncalibrated steady-rate baseline. A new workspace has little history and missing weeks count as zero. The model predicts reports of a recurring pattern, not hardware failures, outages or exact failure times.

**Knowledge graph** follows component mentions to tickets to current citations. Inspect the source before relying on it. This is not an infrastructure dependency inventory.

**Source health** flags documents older than 180 days, identical normalized content, differing content with the same normalized title, opposing instructions with matching subjects, missing verified ticket links and repeated failures. These are review prompts. The opposite-action check covers enable/disable, increase/decrease and start/stop. It cannot understand all contexts.

**Impact** uses all current workspace data. Mean time to resolution and target compliance use tickets with a recorded transition to resolved or closed. Reopening clears the resolution timestamp. Older tickets with unknown timing are excluded. Current assignee totals can change when work is transferred. First-contact rate is based on tickets with reported attempts. Repeated investigations do not count as additional attempts. Editing or deleting a source removes its outcome history, and can invalidate current citations.

Cost is reported effort times the configured hourly rate. Estimated savings subtract all recorded effort on successful tickets from a user-supplied baseline per successful ticket. Negative results are possible. A missing baseline or hourly cost leaves the estimate blank. These figures are not audited savings.

**Rules** lets owners and administrators set resolution targets, cost assumptions and up to ten ordered rules. The first matching rule runs on creation. Both phrases must appear anywhere in the title or description, ignoring case. The second phrase and severity filter are optional. Assign unowned tickets, raise severity to critical or flag the ticket for everyone in the workspace. Remove a rule to stop future applications.

**Active alerts** shows up to 100 active tickets with critical severity, missed targets or a routing flag. The bell checks every 30 seconds while the app is visible and refreshes on focus. Resolving or closing a ticket clears it from this view.

**Dependencies** follows up to 60 declared links. In Rules, enter one connection per line such as `checkout -> payments` and `payments -> redis`. Select redis to trace possible impact through payments to checkout. Each reachable service appears once via a shortest path, even with cycles. Active ticket counts use component mentions. Operators must verify actual impact.

**Impact** shows UTC days for the last 7, 28 or 84 days. Focus a bar for daily counts. Download CSV exports the selected period including zero-activity days. These counts reflect current records and their stored timestamps. Later edits or removals can change prior totals.
