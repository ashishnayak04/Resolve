# Resolve: technical support with evidence, not another chatbot

## Product decision

For a support engineer, the costly step is locating the correct historical incident or runbook, not producing more text. Resolve preserves a working ticket, searches only the current workspace's knowledge, presents verifiable evidence, and records the human decision. It does not make changes to production systems automatically.

## End-to-end workflow

1. A support engineer registers a workspace or enters an isolated synthetic sample workspace.
2. Incidents and service symptoms become tickets; runbooks, logs, and postmortems become knowledge sources.
3. Diagnose using the ticket text and authorized sources. Compare exact error identifiers, affected services, and supporting excerpts. Distinguish a weak retrieval signal from actual probability; abstain when sources conflict or none supports an answer.
4. Inspect references, verify safe checks, add human notes, and explicitly update the ticket status. Record whether the suggested answer was useful.
5. Review ticket counts, audit history, and the knowledge gap. Add or update knowledge as incidents are resolved.

## What makes it different from general AI chat

- Persistent, permission-scoped organizational evidence and ticket history.
- Evidence-first ranking with exact diagnostic error identifiers, not just semantic similarity.
- Source-grounded suggestions, explicit uncertainty, and no autonomous mutation of production.
- Repeatable retrieval and abstention evaluation (not a marketing claim of superiority). Synthetic benchmark measures ranking quality, not production incident MTTR.
- Local-first defaults; optional local model integration rather than a mandatory paid LLM account.

## Release boundaries

The initial release targets a small support team with a single persistent application instance. Before wider production use, validate backup restoration, HTTPS, actual users' access control, traffic limits, provider/model quality, and a representative authorized dataset. No company or customer source data belongs in sample fixtures. Measure time-to-verified-action and correctness on blinded cases against the current support workflow and a generic-chat baseline before making comparative product claims.

Future additions are deployment-specific: SSO, retention and deletion controls, connectors with least-privilege credentials (ticketing, observability), queue workers and persistent search/vector indexes for large corpora, model monitoring, load and recovery tests, multilingual support. They are not claimed as shipped unless implemented and tested.
