# Validate a pilot

Use an approved, de-identified JSON file outside version control. Run `python -m backend.evaluate private.json` locally. Each case sees only sources available before it opened. Include unsupported incidents with a null expected_id. Use the original source revision available at the time. The following example is synthetic.

```json
{
  "documents": [{"id":"db","title":"Postgres pool timeout","kind":"runbook","content":"Cause: Database pool exhaustion.\nResolution: Release idle connections.","available_at":"2026-01-01T00:00:00Z"}],
  "cases": [{"query":"PostgreSQL pool timeout","opened_at":"2026-02-01T00:00:00Z","expected_id":"db","baseline_minutes":35,"assisted_minutes":28}]
}
```

Have reviewers label expected sources before replay. Report supported hits, unsupported abstentions and incorrect recommendations separately. Optional paired durations must come from actual comparable observations. Median differences alone cannot establish causation. Keep the pilot sample, time window and limitations visible alongside any results.
