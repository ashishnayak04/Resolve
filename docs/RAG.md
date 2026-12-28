# How Resolve grounds a recommendation

## Where the data goes

1. Adding a source through `POST /api/documents` stores its full text and workspace ID in PostgreSQL's `documents` table. See [schema.sql](../backend/schema.sql).
2. The ticket analysis endpoint in [app.py](../backend/app.py) combines the title, description and recent notes. [index.py](../backend/rag/index.py) normalizes the query with the same tokenizer used at ingestion. A PostgreSQL GIN index over `document_terms.terms` filters for overlapping terms within the workspace. A ticket cannot retrieve its own published fix.
3. Start in [pipeline.py](../backend/rag/pipeline.py) with `retrieve_and_answer`. Follow `_passages` and `_rank` in [retrieval.py](../backend/rag/retrieval.py), then `_evidence` in [evidence.py](../backend/rag/evidence.py). Passages are built in memory. There is no persistent vector index.
4. The API verifies citations and checks for concurrent edits before saving the result as JSON text in `tickets.diagnosis`. Editing or deleting a source clears saved diagnoses for that workspace.

## How a fix becomes evidence

The writer reviews a searchable title, cause, resolution and verification. The server requires explicit confirmation and checks the ticket revision so a concurrent edit cannot be silently published. [fixes.py](../backend/fixes.py) writes an incident document, its terms, the source ticket link and the new status in one transaction. The API writes audit events in that same transaction. It never copies internal notes into the new document.

The dashboard counts published fixes and distinct other tickets that have cited an existing fix in a supported investigation. Reruns and standalone searches do not increase that ticket count. Deleting the source removes its link, terms and citation records and clears saved workspace diagnoses. To correct a published fix, delete it and publish a reviewed replacement from the original ticket.

Schema version 2 adds the index and publication tables. Startup fills missing term rows for earlier documents. The index narrows candidates before passage scoring, so the standalone ranking fixture and an investigation over a larger database may return different scores. Tokenization changes require rebuilding term rows.

## Ranking and evidence

Resolve passes only documents from the authenticated ticket's organization to its retrieval engine. It ranks bounded passages using BM25-style term weighting, title matches, normalized term overlap and exact error identifiers. It penalizes competing error identifiers (for example, Redis and payment failures can both show HTTP 503).

Resolve uses **deterministic retrieval and extraction**. Keep ranking, evidence selection and response formatting in project code. Do not introduce local or hosted LLMs, pretrained encoders or inference services. Resolve shows a likely prior cause, exact supporting excerpts, and checks quoted from the primary source. A log may corroborate a close match, but it does not by itself justify remediation. Weak or conflicting evidence leads to an abstention. The displayed confidence is a retrieval-support heuristic, not a calibrated probability or proof that the current incident has the same root cause.

Recommendations do not run commands, apply fixes, or contact production systems. Text is untrusted: common embedded prompt directives are omitted, obvious secrets are redacted, and obviously destructive instructions are excluded from recommendations. This is defense in depth, not a general-purpose DLP scanner. Remove sensitive information before ingesting real tickets, and review proposed changes through your normal approval workflow.

## Run the benchmark

From the repository root:

```bash
python -m backend.rag_eval
python -m unittest discover -s tests -p test_rag.py
```

Results on eight **synthetic fixtures**, including two sources sharing HTTP 503:

| Measure | Raw term frequency | Resolve weighted lexical |
| --- | ---: | ---: |
| Recall@1 (6 cases with a known source) | 50% | 100% |
| Recall@3 | 100% | 100% |
| Mean reciprocal rank | 0.75 | 1.00 |

The engine returned the correct cited source **and** expected verification/remediation step in 6/6 supported cases and abstained in 2/2 unsupported cases. The exact demo checkout flow also has its own test: use the Redis retrospective, corroborate with the log, and do not use the misleading payments incident. These intentionally small fixtures validate behavior, not real-ticket accuracy. For a deployment, measure top-k retrieval, citation correctness, abstention precision, and time to a reviewer-confirmed action on a held-out, access-approved corpus.
