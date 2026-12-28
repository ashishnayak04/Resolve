"""Extract source-backed checks and citation excerpts from ranked passages."""
import re
from typing import Any

from .retrieval import Match, _INJECTION, _tokens, sanitize_evidence

_DANGEROUS = re.compile(
    r"\b(?:rm\s+-[a-z]*r[a-z]*f|drop\s+(?:table|database)|truncate\s+table|"
    r"chmod\s+-?R?\s*777|curl\b.*\|\s*(?:ba)?sh|disable\s+(?:security|authentication|"
    r"authorization|access\s+control|tls|certificate verification)|send\s+(?:passwords?|"
    r"secrets?|tokens?|api\s*keys?)\b|delete\s+(?:all|every)\b)\b", re.I
)
_PREFIX = re.compile(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+")
_HEADING = re.compile(
    r"^(symptoms?|cause|root cause|diagnosis|(?:known )?resolution|mitigation|(?:suggested )?fix|"
    r"(?:next )?steps?|verification|verify|validation|checks?|rollback|(?:support )?notes?)\s*:\s*(.*)$", re.I
)
_ACTION = re.compile(
    r"^(?:first\s+|then\s+)?(?:check|confirm|compare|inspect|verify|look|review|"
    r"measure|observe|reproduce|test|validate|collect|open|record|ask|escalate|"
    r"restore|restart|retry|roll back|rollback|increase|decrease|renew|rotate|set|"
    r"update|clear|remove|stop|start|wait|rerun|follow)\b", re.I
)
_NONACTION = {"symptoms", "symptom", "cause", "root cause", "diagnosis", "notes", "support notes"}


def _sentences(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text) if p.strip()]


def _actionable(text: str) -> bool:
    return bool(_ACTION.match(text) and not _DANGEROUS.search(text) and not _INJECTION.search(text))


def _evidence(match: Match, query: str) -> tuple[str, list[str], str]:
    query_terms = set(_tokens(query))
    rows: list[tuple[str, str, bool]] = []
    section = ""
    for original in match.passage.text.splitlines():
        rough = _PREFIX.sub("", original).strip(" #*")
        heading = _HEADING.match(rough)
        if heading:
            section, rough = heading[1].lower(), heading[2]
        for line in _sentences(rough):
            if len(line) > 300 or _DANGEROUS.search(line) or _INJECTION.search(line):
                continue
            rows.append((line, section, _actionable(line) and section not in _NONACTION))

    def value(row: tuple[str, str, bool]) -> float:
        return len(query_terms.intersection(_tokens(row[0]))) + (1.5 if row[1] in {"cause", "root cause", "diagnosis"} else 0)

    facts = [row for row in rows if not row[2]]
    causes = [row for row in facts if row[1] in {"cause", "root cause", "diagnosis"}]
    fact = max(causes or facts, key=value, default=("", "", False))[0]
    if not fact:
        fact = max(rows, key=value, default=("", "", False))[0]
    excerpt_parts: list[str] = []
    if fact:
        original_fact = next((line.strip() for line in match.passage.text.splitlines() if fact in line), fact)
        excerpt_parts.append(original_fact[:330])
    steps: list[str] = []
    for line, _, action in rows:
        if action and len(line) >= 12 and line not in steps:
            steps.append(line)
            original_step = next((row.strip() for row in match.passage.text.splitlines() if line in row), line)
            if original_step not in excerpt_parts:
                excerpt_parts.append(original_step[:330])
            if len(steps) >= 4:
                break
    if not excerpt_parts and rows:
        excerpt_parts.append(rows[0][0])
    return fact, steps, "\n".join(excerpt_parts)[:1650]


def _citation(match: Match, excerpt: str) -> dict[str, Any]:
    doc = match.passage.document
    return {"id": doc.get("id"), "title": sanitize_evidence(doc.get("title"))[:250],
            "source": sanitize_evidence(doc.get("source"))[:500], "excerpt": excerpt, "score": round(match.score, 3)}
