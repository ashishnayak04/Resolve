"""Evaluate time-separated, already approved cases locally. No ticket text in output."""
import argparse
from datetime import datetime
import json
from pathlib import Path
from statistics import median

from .rag import retrieve_and_answer
from .rag.index import terms


def instant(value):
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("Include a timezone.")
    return stamp


def evaluate(dataset):
    docs = dataset["documents"]
    if len({d["id"] for d in docs}) != len(docs) or not dataset["cases"]:
        raise ValueError("Use unique source IDs and at least one case.")
    indexed = [(d, instant(d["available_at"]), set(terms(d["title"] + "\n" + d["content"]))) for d in docs]
    hits = abstentions = unsupported = wrong = 0
    differences = []
    for case in dataset["cases"]:
        cutoff = instant(case["opened_at"])
        available = [d for d, date, _ in indexed if date < cutoff]
        expected = case["expected_id"]
        if expected is not None and not any(d["id"] == expected for d in available):
            raise ValueError("Expected source unavailable at incident time.")
        query = case["query"]
        tokens = set(terms(query[:8000]))
        pool = [d for d, date, keys in indexed if date < cutoff and keys & tokens]
        result = retrieve_and_answer(query, pool)
        if expected is None:
            unsupported += 1
            abstentions += int(result["abstained"])
        if not result["abstained"]:
            if result["citations"][0]["id"] == expected:
                hits += 1
            else:
                wrong += 1
        if "baseline_minutes" in case and "assisted_minutes" in case:
            before, after = case["baseline_minutes"], case["assisted_minutes"]
            if not all(isinstance(v, (int, float)) and 0 <= v <= 525600 for v in (before, after)):
                raise ValueError("Invalid duration.")
            differences.append(before - after)
    return {"cases": len(dataset["cases"]), "supported": len(dataset["cases"]) - unsupported,
            "correct_primary_sources": hits, "unsupported": unsupported, "correct_abstentions": abstentions,
            "incorrect_recommendations": wrong, "paired_observations": len(differences),
            "median_minutes_saved": median(differences) if differences else None}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    try:
        print(json.dumps(evaluate(json.loads(parser.parse_args().dataset.read_text(encoding="utf-8-sig"))), indent=2))
    except (ValueError, TypeError, KeyError, OSError, AttributeError):
        raise SystemExit("Invalid evaluation data. Check required fields, dates and source IDs.") from None
