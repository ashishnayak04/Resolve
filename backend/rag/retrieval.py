"""Clean sources, split them into passages and rank the best matches."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import math
import re
from typing import Any

from .vocabulary import normalize


_WORD = re.compile(r"[a-z][a-z0-9]*(?:[-_.][a-z0-9]+)*|\d+", re.I)
_CODE = re.compile(r"\b(?:[45]\d{2}|[A-Z]{2,12}[-_]\d{2,7}|E[A-Z]{4,15}|(?:[A-Z][A-Z0-9]{1,20}_){1,5}[A-Z0-9]{2,21})\b")
_STOP = set("""a about after all also am an and any are as at be because been before
but by can cannot could did do does during for from had has have here how i in
into is it its just may me my of on only or our out please should so than that
the their then there these they this those to too under up use using was we
were what when where which who why will with would you your help issue problem
error fix resolve troubleshooting find suggest recommend http status code""".split())
_INJECTION = re.compile(
    r"ignore\s+(?:all\s+)?(?:previous|prior|above|other|earlier)\s+(?:instructions|rules|messages)|"
    r"system\s+(?:prompt|message)|developer\s+message|"
    r"reveal\s+(?:the\s+)?(?:secrets?|passwords?|api\s*keys?)|"
    r"you are (?:chatgpt|an ai|a language model)|"
    r"\b(?:assistant|system|developer)\s*:\s*(?:ignore|output|reveal|obey)|"
    r"<\s*/?\s*(?:system|assistant|developer)\s*>", re.I
)
_SECRET = re.compile(
    r"(?i)\b((?:access[_ -]?token|api[_ -]?key|client[_ -]?secret|password|token|secret)"
    r"\s*[:=]\s*)[\x22\x27]?[^\s,;\x22\x27]+[\x22\x27]?|\b(Bearer\s+)[A-Za-z0-9._~+/=-]+"
)
_PEM = re.compile(r"-----BEGIN [^-\n]+PRIVATE KEY-----.*?-----END [^-\n]+PRIVATE KEY-----", re.S)
_MAX_SOURCE_CHARS = 64_000
_MAX_CHUNKS = 3000


def sanitize_evidence(value: Any) -> str:
    """Normalize literal source lines, removing common prompt directives and redacting secrets."""
    text = _PEM.sub("[private key redacted]", str(value or ""))
    text = _SECRET.sub(lambda match: (match[1] or match[2]) + "[redacted]", text)
    return "\n".join(line.strip() for line in text.splitlines() if not _INJECTION.search(line)).strip()


def _stem(term: str) -> str:
    if term.endswith("ies") and len(term) > 4:
        return term[:-3] + "y"
    if term.endswith("s") and len(term) > 4 and not term.endswith(("ss", "us", "is")):
        return term[:-1]
    return term


def _tokens(value: str) -> list[str]:
    words = [word.lower() for word in _WORD.findall(normalize(value))]
    result: list[str] = []
    for word in words:
        if word in _STOP or (word.isdecimal() and len(word) < 3):
            continue
        result.append(_stem(word))
        if any(separator in word for separator in "-_."):
            result.extend(_stem(part) for part in re.split(r"[-_.]", word)
                          if len(part) >= 3 and part not in _STOP)
    return result


def _codes(text: str) -> set[str]:
    return {code.upper() for code in _CODE.findall(text)}


@dataclass(slots=True)
class Passage:
    document: dict[str, Any]
    text: str
    body: Counter
    title: Counter
    codes: set[str]


def _passages(documents: list[dict], query_terms: set[str], query_codes: set[str]) -> list[Passage]:
    result: list[Passage] = []
    quota = max(1, _MAX_CHUNKS // max(1, len(documents)))
    for document in documents[:_MAX_CHUNKS]:
        document_passages: list[Passage] = []
        body = sanitize_evidence(str(document.get("content") or "")[:_MAX_SOURCE_CHARS])
        title = sanitize_evidence(str(document.get("title") or "")[:400])
        label = Counter(_tokens(title))
        lines: list[str] = []
        total = 0

        def add() -> None:
            if not lines:
                return
            segment = "\n".join(lines)
            counts = Counter(_tokens(segment))
            if counts:
                document_passages.append(Passage(document, segment, counts, label, _codes(title + "\n" + segment)))

        for line in body.splitlines():
            if not line:
                continue
            for i in range(0, len(line), 1500):
                piece = line[i:i + 1500]
                if total + len(piece) > 2300 and lines:
                    add()
                    lines = lines[-1:] if len(lines[-1]) < 450 else []
                    total = sum(map(len, lines))
                lines.append(piece)
                total += len(piece)
        add()
        if len(document_passages) > quota:
            # Keep the most relevant passages from each document so a few
            # large recent documents cannot crowd an older source out entirely.
            document_passages.sort(
                key=lambda p: len(query_terms & p.body.keys()) + 2 * len(query_codes & p.codes),
                reverse=True,
            )
        result.extend(document_passages[:quota])
    return result


@dataclass(slots=True)
class Match:
    passage: Passage
    score: float
    coverage: float
    exact_codes: int
    matches: int


def _rank(query: str, documents: list[dict], *, baseline: bool = False) -> list[Match]:
    query_word_set = set(_tokens(query))
    if not query_word_set or not documents:
        return []
    codes = _codes(query)
    passages = _passages(documents, query_word_set, codes)
    if not passages:
        return []
    frequencies: Counter = Counter()
    for p in passages:
        frequencies.update(query_word_set.intersection(p.body.keys() | p.title.keys()))
    size = len(passages)
    weights = {term: math.log1p((size - frequencies[term] + 0.5) / (frequencies[term] + 0.5))
               for term in query_word_set}
    denom = sum(weights.values())
    averages = sum(sum(p.body.values()) for p in passages) / size
    results: list[Match] = []
    specific_codes = {code for code in codes if not code.isdecimal()}
    for p in passages:
        found = query_word_set.intersection(p.body.keys() | p.title.keys())
        diagnostic_matches = len(codes & p.codes)
        coverage = sum(weights[term] for term in found) / denom
        weight = 1.2 * (0.3 + 0.7 * (sum(p.body.values()) / max(1, averages)))
        bm25 = 0.0
        similarity = 0.0
        title_hits = 0.0
        for term in found:
            occurrences = p.body[term] + 1.6 * p.title[term]
            bm25 += weights[term] * occurrences * 2.2 / (occurrences + weight)
            similarity += weights[term] * (1 + math.log(occurrences)) if occurrences >= 1 else 0.0
            if p.title[term]:
                title_hits += weights[term]
        # Baseline is deliberately simple body/title occurrence retrieval.
        if baseline:
            score = float(sum(p.body[term] + p.title[term] for term in found))
        else:
            density_norm = math.sqrt(max(1, sum(p.body.values())))
            score = (0.46 * coverage + 0.24 * min(1.0, bm25 / (denom * 1.8)) +
                     0.10 * min(1.0, similarity / (denom * density_norm) * 5) +
                     0.10 * (title_hits / denom) + 0.12 * diagnostic_matches / max(1, len(codes)))
            specific_source_codes = {code for code in p.codes if not code.isdecimal()}
            if codes and p.codes and not diagnostic_matches:
                score *= 0.72
            elif specific_codes and specific_source_codes and not (specific_codes & specific_source_codes):
                score *= 0.78
        results.append(Match(p, min(1.0, score) if not baseline else score,
                             coverage, diagnostic_matches, len(found)))
    results.sort(key=lambda item: item.score, reverse=True)
    deduplicated: list[Match] = []
    seen: set[Any] = set()
    for match in results:
        doc_id = match.passage.document.get("id")
        key = str(doc_id) if doc_id is not None else id(match.passage.document)
        if match.score and key not in seen:
            seen.add(key)
            deduplicated.append(match)
    return deduplicated
