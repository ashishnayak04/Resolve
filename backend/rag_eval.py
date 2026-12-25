"""Synthetic, deterministic support benchmark: python -m backend.rag_eval."""
from __future__ import annotations

import json
from collections import Counter
from time import perf_counter
from .rag import _rank, retrieve_and_answer


def _doc(id: str, title: str, kind: str, content: str) -> dict:
    return dict(id=id, title=title, kind=kind, source=f"synthetic:{id}", content=content)


DOCUMENTS = [
    _doc("db", "Checkout 503: database connection-pool exhaustion", "runbook", """
Symptoms: Checkout returns HTTP 503 while database pool utilization is pinned and connection acquisition times out.
Cause: Checkout workers have consumed all database connections; healthy payment probes rule out payment outage.
Resolution: Check database pool saturation on each checkout instance.
Verify: Confirm successful staging checkout requests after pool utilization normalizes.
"""),
    _doc("gateway", "Checkout 503: payment gateway outage", "resolved_incident", """
Symptoms: Checkout reports HTTP 503 and payment provider health probes return HTTP 503. Database pool usage is normal.
Cause: The payment gateway cannot accept new requests; purchase traffic fails before authorization.
Resolution: Check the payment provider incident page.
Verification: Confirm payment authorizations succeed before closing the incident.
"""),
    _doc("keywords", "Archived checkout log", "logs", """
Checkout checkout checkout checkout checkout checkout checkout checkout checkout checkout 503 503 503 503 503 503 503 503 503 503 pool pool pool pool pool pool pool pool pool pool database database database database database database database database database database connection connection connection connection connection connection payment payment payment payment payment payment payment payment payment payment gateway gateway gateway gateway gateway gateway gateway gateway gateway gateway authorization authorization authorization authorization authorization authorization authorization outage outage outage outage outage.

Notes: Archived query examples only. No incident or remediation was established.
"""),
    _doc("authentication", "Inventory 401: expired service credentials", "runbook", """
Symptoms: Inventory sync requests return HTTP 401 and the machine credential has expired.
Cause: A sync worker is still using the previous short-lived credential.
Resolution: Check the credential issue and expiry timestamps without copying credentials.
Verification: Confirm one inventory sync job completes in staging after credential renewal.
"""),
    _doc("dns", "Receipt mail failure: SMTP host DNS resolution", "runbook", """
Symptoms: Receipt email queue grows and the mail worker reports ENOTFOUND for the SMTP hostname.
Cause: The SMTP DNS name fails to resolve; no connection was made to the relay.
Resolution: Check the hostname against the configured staging mail relay.
Verification: Verify DNS resolution from the worker network and send a single synthetic receipt.
"""),
    _doc("migration", "Checkout 500: incomplete database migration", "resolved_incident", """
Symptoms: Checkout HTTP 500 starts after a deployment and logs report missing relation payment_attempts.
Cause: The application version expects the payment_attempts relation before the migration ran.
Resolution: Check migration history in the staging database against the deployed release.
Verification: Verify the expected relation exists and rerun a synthetic checkout.
"""),
    _doc("queue", "Notification backlog: paused worker queue", "runbook", """
Symptoms: Notification backlog grows but new worker jobs do not start after a manual queue pause.
Cause: The notification queue is paused while producers still enqueue jobs.
Resolution: Confirm the pause was not deliberately applied by the on-call owner.
Verification: Check queue depth and track one synthetic notification through delivery.
"""),
]

CASES = [
    ("Checkout HTTP 503 with database connection pool saturation; acquisition timeout", "db", "pool saturation"),
    ("Checkout 503 payment gateway outage; authorization probes also fail", "gateway", "incident page"),
    ("Inventory sync 401 expired machine credential", "authentication", "expiry timestamps"),
    ("Receipt email SMTP ENOTFOUND and hostname DNS failure", "dns", "staging mail relay"),
    ("Checkout 500 after deployment missing relation payment_attempts", "migration", "migration history"),
    ("Notification backlog grows after manual queue pause; jobs don't start", "queue", "pause was not"),
    ("Android camera black screen from hardware sensor overheating", None, None),
    ("   ", None, None),
]


def benchmark() -> dict:
    totals = {mode: {"recall_at_1": 0, "recall_at_3": 0, "mrr": 0.0}
              for mode in ("raw_term_frequency", "weighted_lexical")}
    supported = sum(expected is not None for _, expected, _ in CASES)
    predicted_abstentions = correct_abstentions = correct_grounding = 0
    details = []
    answer_modes: Counter[str] = Counter()
    elapsed = []
    for query, expected, step_fragment in CASES:
        start = perf_counter()
        result = retrieve_and_answer(query, DOCUMENTS)
        elapsed.append(perf_counter() - start)
        predicted_abstentions += int(result["abstained"])
        answer_modes[result["mode"]] += 1
        if expected is None:
            correct_abstentions += int(result["abstained"])
        else:
            for mode, baseline in (("raw_term_frequency", True), ("weighted_lexical", False)):
                ranked = [match.passage.document["id"] for match in _rank(query, DOCUMENTS, baseline=baseline, semantic_enabled=False)[0]]
                if expected in ranked:
                    position = ranked.index(expected) + 1
                    totals[mode]["recall_at_1"] += int(position == 1)
                    totals[mode]["recall_at_3"] += int(position <= 3)
                    totals[mode]["mrr"] += 1 / position
            correct_grounding += int(not result["abstained"] and result["citations"][0]["id"] == expected and
                                     any(step_fragment in step for step in result["steps"]))
        details.append({"query": query, "expected": expected, "retrieved": [c["id"] for c in result["citations"]],
                        "abstained": result["abstained"], "mode": result["mode"]})
    return {
        "data": "Synthetic fixtures; not a production accuracy claim.",
        "supported_tickets": supported,
        "unsupported_tickets": len(CASES) - supported,
        "ranking": {mode: {metric: round(value / supported, 3) for metric, value in metrics.items()}
                    for mode, metrics in totals.items()},
        "correct_source_and_step": correct_grounding,
        "correct_abstentions": correct_abstentions,
        "predicted_abstentions": predicted_abstentions,
        "answer_modes": dict(sorted(answer_modes.items())),
        "diagnosis_seconds": round(sum(elapsed), 3),
        "cases": details,
    }


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
