# Resolve: technical support with evidence, not another chatbot

## Product decision

For a support engineer, the costly step is locating the correct historical incident or runbook, not producing more text. Resolve preserves a working ticket, searches only the current workspace's knowledge, presents verifiable evidence, and records the human decision. It does not make changes to production systems automatically.

## End-to-end workflow

1. A support engineer registers a workspace or enters an isolated synthetic sample workspace.
2. Incidents and service symptoms become tickets; runbooks, logs, and postmortems become knowledge sources.
3. Diagnose using the ticket text and authorized sources. Compare exact error identifiers, affected services, and supporting excerpts. Distinguish a weak retrieval signal from actual probability; abstain when sources conflict or none supports an answer.
4. Inspect references, verify safe checks, add human notes, and explicitly update the ticket status. Record whether the suggested answer was useful.
5. Publish a reviewed fix from the ticket and follow its citations on other tickets. Track published fixes and citing tickets on Overview.

## What makes it different from general AI chat

- Persistent, permission-scoped organizational evidence and ticket history.
- Ranking by exact diagnostic identifiers, term weights and title matches.
- Source-grounded suggestions, explicit uncertainty, and no autonomous mutation of production.
- Repeatable retrieval and abstention evaluation (not a marketing claim of superiority). Synthetic benchmark measures ranking quality, not production incident MTTR.
- Use only in-house retrieval and extraction logic. No hosted or local LLMs or pretrained models.

## Release boundaries

The initial release targets a small support team with a single persistent application instance. Before wider production use, validate backup restoration, HTTPS, actual users' access control, traffic limits, retrieval quality, and a representative authorized dataset. No company or customer source data belongs in sample fixtures. Measure time-to-verified-action and correctness on blinded cases against the current support workflow and a generic-chat baseline before making comparative product claims.

Future additions are deployment-specific: SSO, retention and deletion controls, connectors with least-privilege credentials (ticketing, observability), background indexing for large corpora, retrieval monitoring, load and recovery tests, multilingual support. They are not claimed as shipped unless implemented and tested.
