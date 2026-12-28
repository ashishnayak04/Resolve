import unittest

from backend.evaluate import evaluate
from backend.rag import retrieve_and_answer

DOC = {"id": "db", "title": "PostgreSQL login timeout",
       "content": "Cause: Database login timeout after deployment.\nResolution: Check database access permissions.",
       "kind": "guide", "available_at": "2025-01-01T00:00:00Z"}


class ReplayTests(unittest.TestCase):
    def test_paraphrase_and_error_code_conflict(self):
        result = retrieve_and_answer("Postgres sign in timed out after rollout", [DOC])
        self.assertFalse(result["abstained"])
        self.assertIn("Database login timeout", result["citations"][0]["excerpt"])
        conflict = DOC | {"title": DOC["title"] + " DB_AUTH_01"}
        self.assertTrue(retrieve_and_answer("PostgreSQL login timeout DB_AUTH_02", [conflict])["abstained"])

    def test_future_sources_never_enter_replay(self):
        case = {"query": "Postgres sign in timed out", "opened_at": "2024-01-01T00:00:00Z", "expected_id": None}
        later = case | {"opened_at": "2026-01-01T00:00:00Z", "expected_id": "db",
                        "baseline_minutes": 10, "assisted_minutes": 13}
        metrics = evaluate({"documents": [DOC], "cases": [case, later]})
        self.assertEqual(metrics["correct_abstentions"], 1)
        self.assertEqual(metrics["correct_primary_sources"], 1)
        self.assertEqual(metrics["median_minutes_saved"], -3)
        with self.assertRaises(ValueError):
            evaluate({"documents": [DOC], "cases": [case | {"expected_id": "db"}]})
