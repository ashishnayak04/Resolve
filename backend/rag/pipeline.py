"""Public search and diagnosis workflows. Callers supply authorized sources only."""
from .retrieval import _rank, _codes, _tokens, sanitize_evidence
from .evidence import _citation, _evidence

_NO_MATCH = "I couldn't find enough matching evidence to recommend a fix. Capture the exact error, affected service, and recent changes, then search again."
_AMBIGUOUS = "The available sources support more than one explanation. Compare their symptoms and verification checks before making a change."


def search_documents(query: str, docs: list[dict], limit: int = 5) -> list[dict]:
    """Rank authorized sources without presenting a generated recommendation."""
    clean = sanitize_evidence(query[:8000])
    ranked = _rank(clean, docs)
    return [_citation(match, _evidence(match, clean)[2]) for match in ranked[:max(0, min(limit, 20))]]


def retrieve_and_answer(query: str, docs: list[dict]) -> dict:
    """Return cited facts and source-backed steps, or explicitly abstain."""
    clean = sanitize_evidence(query[:8000])
    ranked = _rank(clean, docs)
    mode = "lexical-extractive"
    abstention = {"answer": _NO_MATCH, "confidence": 0.0, "abstained": True,
                  "citations": [], "steps": [], "mode": mode}
    if not ranked:
        return abstention
    query_codes = _codes(clean)
    specific_codes = {code for code in query_codes if not code.isdecimal()}
    if specific_codes:
        ranked = [m for m in ranked if not (source_codes := {c for c in m.passage.codes if not c.isdecimal()})
                  or source_codes & specific_codes]
    if not ranked:
        return abstention
    lead = ranked[0]
    has_shared_code = lead.exact_codes > 0
    # A code alone is not evidence of a cause. Require at least one other matched
    # search term and proportional coverage; low scores may still be shown in search.
    if (lead.matches < 2 or
            lead.coverage < (0.17 if has_shared_code else 0.24) or
            lead.score < (0.16 if has_shared_code else 0.19) or
            (query_codes and lead.passage.codes and not has_shared_code and lead.coverage < 0.6)):
        return abstention
    shortlist = [m for m in ranked[:3] if m.matches >= 2 and m.score >= lead.score * 0.74
                 and (not has_shared_code or m.exact_codes)]
    if lead not in shortlist:
        shortlist.insert(0, lead)
    evidence = [(m, *_evidence(m, clean)) for m in shortlist[:3]]
    evidence = [entry for entry in evidence if entry[1] and entry[3]]
    if not evidence:
        return abstention
    if len(evidence) > 1:
        other = evidence[1][0]
        steps_a, steps_b = evidence[0][2], evidence[1][2]
        common = set(_tokens(" ".join(steps_a))) & set(_tokens(" ".join(steps_b)))
        if (other.exact_codes == lead.exact_codes and lead.score - other.score < 0.035 and
                abs(lead.coverage - other.coverage) < 0.10 and steps_a and steps_b and not common):
            return {**abstention, "answer": _AMBIGUOUS,
                    "citations": [_citation(match, excerpt) for match, _, _, excerpt in evidence]}
    # Only break close ties after the relevance, ambiguity and safety checks.
    # Beta(2,2) shrinks small samples toward neutral. Never promote a log.
    def adjusted(entry):
        match = entry[0]
        doc = match.passage.document
        posterior = (doc.get("wins", 0) + 2) / (doc.get("trials", 0) + 4)
        return match.score * (1 + .16 * (posterior - .5))

    if evidence[0][2]:
        eligible = [e for e in evidence if e[2] and e[0].exact_codes == evidence[0][0].exact_codes
                    and e[0].score >= .90 * evidence[0][0].score
                    and e[0].passage.document.get("kind") != "log"]
        if eligible:
            best = max(eligible, key=adjusted)
            evidence.insert(0, evidence.pop(evidence.index(best)))
    observation = None
    # A recent log may match the ticket very closely but cannot prove a fix.
    # Prefer a comparably relevant source with actual steps and retain the log
    # as separately cited corroboration. Never borrow actions from a weaker cause.
    if (not evidence[0][2] and str(evidence[0][0].passage.document.get("kind", "")).lower() in {"log", "logs"}):
        first = evidence[0][0]
        for index, (candidate, _, steps, _) in enumerate(evidence[1:], start=1):
            if steps and candidate.score >= first.score * 0.84 and candidate.exact_codes >= first.exact_codes:
                observation = evidence.pop(0)
                evidence.insert(0, evidence.pop(index - 1))
                break
    if evidence[0][2]:
        primary = evidence[0][0]
        specific = {code for code in query_codes if not code.isdecimal()}
        supporting_logs = [
            row for row in evidence[1:]
            if str(row[0].passage.document.get("kind", "")).lower() in {"log", "logs"}
            and not row[2] and row[0].score >= primary.score * 0.80
            and row[0].exact_codes >= primary.exact_codes
            and (not specific or specific & row[0].passage.codes)
        ]
        if observation is None and supporting_logs:
            observation = supporting_logs[0]
    match, fact, steps, excerpt = evidence[0]
    # Do not blend advice from lookalike runs; steps only come from the cited primary source.
    title = sanitize_evidence(match.passage.document.get("title"))[:180] or "the highest-ranked source"
    answer = f'The closest match is {title}: “{fact}”'
    if not steps:
        answer += " The source does not provide a verifiable next step."
    else:
        answer += " Verify the match before applying the documented steps."
    confidence = min(0.92, 0.22 + 0.48 * match.coverage + 0.15 * bool(match.exact_codes) +
                     0.08 * bool(steps))
    citations = [_citation(match, excerpt)]
    if observation and match.score >= observation[0].score * 0.84 and match.exact_codes >= observation[0].exact_codes:
        citations.append(_citation(observation[0], observation[3]))
    return {"answer": answer, "confidence": round(confidence, 2), "abstained": False,
            "citations": citations, "steps": steps, "mode": mode}
