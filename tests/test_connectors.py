import os
import sys
import unittest
from unittest.mock import patch

from backend import bridge

from backend.connectors import PROVIDERS, convert
from backend.schemas import IntakeTicket, NewDocument


class AdapterTests(unittest.TestCase):
    def test_all_shapes(self):
        alert = {"alerts": [{"labels": {"alertname": "Cache unreachable"}, "startsAt": "2026-01-01"}]}
        cases = {
            "jira": {"issue": {"key": "R-16", "fields": {"summary": "Cache unreachable"}}},
            "github": {"issue": {"id": 45, "title": "Cache unreachable"}},
            "zendesk": {"ticket": {"id": 46, "subject": "Cache unreachable"}},
            "slack": {"event": {"ts": "1", "text": "Cache unreachable"}},
            "teams": {"id": "2", "body": {"content": "<p>Cache unreachable</p>"}},
            "sentry": {"data": {"issue": {"id": "3", "title": "Cache unreachable"}}},
            "grafana": alert, "prometheus": alert,
            "confluence": {"id": "4", "title": "Cache guide", "body": {"storage": {"value": "Check the cache."}}},
            "notion": {"results": [{"type": "paragraph", "paragraph": {"rich_text": [{"plain_text": "Check the cache."}]}}]},
        }
        self.assertEqual(set(cases), set(PROVIDERS))
        for provider, payload in cases.items():
            with self.subTest(provider=provider):
                record, = convert(provider, payload)
                self.assertIsInstance(record, NewDocument if provider in ("confluence", "notion") else IntakeTicket)
                self.assertEqual(convert(provider, payload)[0], record)

    def test_bridge_batches_records_and_keeps_credentials_separate(self):
        env = {"RESOLVE_PROVIDER_URL": "https://provider.example/issues", "RESOLVE_PROVIDER_AUTH": "Bearer provider",
               "RESOLVE_BASE_URL": "https://resolve.example", "RESOLVE_INTAKE_TOKEN": "sender"}
        fixture = {"issues": [{"key": "A-10", "fields": {"summary": "Cache unreachable"}}]}
        with patch.dict(os.environ, env), patch.object(sys, "argv", ["bridge", "jira", "--submit"]), \
                patch.object(bridge, "request", side_effect=[fixture, {"id": "r", "duplicate": False}]) as send:
            bridge.main()
        self.assertEqual(send.call_args_list[0].args[1], "Bearer provider")
        self.assertEqual(send.call_args_list[1].args, ("https://resolve.example/api/intake/tickets", "Bearer sender"))
        self.assertEqual(send.call_args.kwargs["data"]["title"], "Cache unreachable")
        with self.assertRaises(ValueError):
            bridge.request("http://provider.example", "Bearer example")

    def test_duplicate_ids_are_provider_scoped(self):
        slack = convert("slack", {"ts": "1", "text": "Cache unreachable"})[0]
        teams = convert("teams", {"id": "1", "body": {"content": "Cache unreachable"}})[0]
        self.assertNotEqual(slack.external_id, teams.external_id)
