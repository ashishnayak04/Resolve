from datetime import datetime, timezone
import unittest

from backend.intelligence import fingerprint, recurrence, related
from backend.reports import health


class IntelligenceTests(unittest.TestCase):
    def test_specific_codes_and_conflicts(self):
        first = {"id": "a", "title": "Scanner USB disconnect", "description": "SCAN_PWR_07 v3.1 at device.usb()"}
        second = first | {"id": "b", "description": "SCAN_PWR_09 v3.1 at device.usb()"}
        self.assertEqual(fingerprint(first)["codes"], ["SCAN_PWR_07"])
        self.assertEqual(fingerprint(first)["frames"], ["device.usb"])
        self.assertEqual(related(first, [second])["similar"], [])

    def test_surge_compares_previous_four_weeks(self):
        now = datetime(2026, 2, 15, tzinfo=timezone.utc)
        row = {"title": "Cache error", "description": "REDIS_CONN_TIMEOUT", "status": "open"}
        rows = [row | {"id": str(i), "created_at": now.isoformat()} for i in range(3)]
        self.assertTrue(recurrence(rows, now)[0]["surge"])
        rows.extend(row | {"id": str(i), "created_at": "2026-02-01T00:00:00+00:00"} for i in range(3, 11))
        self.assertFalse(recurrence(rows, now)[0]["surge"])

    def test_health_flags_reversed_guidance_and_duplicates(self):
        row = {"id": "a", "title": "Cache config", "kind": "guide", "content": "Enable cache retries.",
               "updated_at": "2024-01-01T00:00:00+00:00", "verified": False, "wins": 0, "losses": 2}
        docs = health([row, row | {"id": "b"}, row | {"id": "c", "content": "Disable cache retries."}],
                      datetime(2026, 2, 15, tzinfo=timezone.utc))
        self.assertIn("Duplicate of Cache config", docs[1]["reasons"])
        self.assertIn("Opposing instruction in Cache config", docs[2]["reasons"])
        self.assertIn("Over 180 days old", docs[0]["reasons"])
