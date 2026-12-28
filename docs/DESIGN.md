# Resolve design direction

Resolve is a queue-to-evidence workspace for a support engineer on call. Its advantage over opening a chat assistant is that the ticket, the team's source material, the exact evidence behind a suggestion, and the decision history are already together. Don't make the main screen a chat composer.

## Main journey

1. Open the synthetic demo or create an authenticated workspace.
2. Open the highest-severity active ticket on Overview. The oldest ticket wins a tie. Alternatively, scan and filter the ticket queue by severity and state. Keep the title and current status readable without opening a ticket.
3. Select a ticket, reread the incident description, and run the analysis deliberately. Keep the original report visible.
4. Inspect the cited source and a verbatim excerpt before using a recommendation. A short next-action list is more valuable than lengthy generated prose.
5. Add a note or update the ticket state. No generated suggestion automatically changes a ticket or runs a command.
6. If evidence is insufficient, say “No reliable match” and offer a useful next step: add a relevant source, improve the ticket description, or search the knowledge base. Record feedback separately from ticket status.

## Layout and visual language

- Desktop: a persistent workspace navigation of about 216px, a selectable ticket queue around 300px, and one flexible reading pane. Favor 65–72 characters per line for prose and a compact status/timestamp row. Avoid decorative panels or a generic wall of dashboard cards.
- Mobile: prioritize one pane at a time with a labeled back-to-queue action. Place cited sources immediately below the analysis. Keep task order intact and use no horizontal page scroll at 390px.
- Use graphite text on white and cool gray surfaces. Baseline tokens: canvas `#f5f7f6`, surface `#ffffff`, text `#1b2432`, muted text `#5c687a`, divider `#dfe4eb`, action `#165a59`. Color only reinforces a written severity/status label.
- Prefer thin separators and 6–10px corners. Reserve elevation for overlays. Use SVG line icons for recurring navigation and actions, tabular numerals for counts, and a monospace face for incident IDs and literal logs.
- Keep the primary action legible, the controls close to the thing they modify, and routine motion unnecessary.

## Trust and accessibility checks

- Label retrieval confidence as an evidence-strength signal, not a probability that the answer is correct. Distinguish original report, cited evidence, suggested action, human notes, and audit activity.
- Give every citation a stable source title/label and exact excerpt. A keyboard user should be able to inspect the same evidence as a pointer user.
- Test visible keyboard focus, a logical focus order, Escape/focus restoration for overlays, non-color states, 44px where feasible on touch, and main-action success/error announcements. A screenshot alone does not certify assistive-technology compatibility.
- Review both a grounded demo ticket and the insufficient-evidence flow end to end; include a long title, source text, and validation errors at phone width.
