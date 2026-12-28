# Operating Resolve

Complete [local setup](../README.md#local-development) first. Run commands from the repository root.

## Production-style local run

From the repository root with the Python environment active, build the frontend and serve it alongside the API. Use this private first run to create the owner account.

```sh
npm --prefix frontend ci
npm --prefix frontend run build
RESOLVE_ENV=production \
RESOLVE_SIGNUP=1 \
RESOLVE_PUBLIC_ORIGIN=http://localhost:8000 \
RESOLVE_STATIC_DIR="$PWD/frontend/dist" \
uvicorn backend.app:app --host 127.0.0.1 --port 8000 --workers 1
```

Open http://localhost:8000 and create the owner account. Stop Uvicorn and restart with `RESOLVE_SIGNUP=0`. Check readiness at http://localhost:8000/api/ready.

## Connect a ticket source

An owner can create or rotate a workspace intake token in **Workspace settings**. Copy it once into the sending service's secret store. The token only opens tickets in that workspace; it does not grant access to existing tickets, knowledge, or account administration. Rotate it if exposed and revoke it to stop intake.

Send an HTTPS POST from an authorized connector, monitoring tool, or support relay. Set `RESOLVE_BASE_URL` to your app origin and inject `RESOLVE_INTAKE_TOKEN` from the sender's secret store. Here is a synthetic payload:

```sh
curl --fail-with-body -X POST "$RESOLVE_BASE_URL/api/intake/tickets" \
  -H "Authorization: Bearer $RESOLVE_INTAKE_TOKEN" \
  -H 'Content-Type: application/json' \
  --data '{
    "title": "Synthetic checkout probe failed",
    "description": "Staging probe recorded HTTP 503 after the configuration rollout.",
    "severity": "high",
    "source": "checkout-probe",
    "external_id": "checkout-probe:staging:evt-184"
  }'
```

A new event returns `201`. Retrying the same `external_id` returns `200` and only the original ticket ID with `duplicate: true`. Include the source in the ID to avoid collisions with other senders. This endpoint only receives events. Ticket creation never executes a fix. For scheduled polling see [the operator guide](INTEGRATIONS.md#scheduled-ticket-feed).

Workspace owners or admins can generate a single-use invitation for a teammate's exact email and choose a role. Invite links expire after 24 hours; send them privately to the intended person. Only owners can invite admins.

## Stage before inviting users

- Put an HTTPS reverse proxy in front of the service, set `RESOLVE_PUBLIC_ORIGIN` to the exact public origin, keep the Uvicorn port private, and leave demo off. The loopback HTTP exception is for local use only. Bootstrap the intended owner on a private or firewalled instance; leave `RESOLVE_SIGNUP=0` once it is created. That prevents new standalone workspaces while keeping invitation redemption available.
- Use a dedicated PostgreSQL database. Keep encrypted backups off-host and test restoration with `pg_dump -Fc` and `pg_restore` against a disposable database. Configure credentials via a PostgreSQL password file or secret manager.
- Writes currently serialize per schema through a PostgreSQL transaction lock to protect quota checks and intake deduplication. Load-test before increasing traffic.
- Route liveness to `/api/health` and readiness to `/api/ready`. Restrict access to shared staging, configure proxy request/rate limits and monitoring, and test onboarding, account isolation, and both evidence and abstention under HTTPS.
- Decide what tickets and logs the organization may ingest, how long to keep them, and who is permitted to see them. Don't share the PostgreSQL database or backups as demo files.
