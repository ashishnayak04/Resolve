# Resolve

Resolve is an evidence-first workspace for technical support teams. Start with a ticket, retrieve relevant runbooks and previous incidents from your own knowledge base, and review a proposed resolution with its sources before acting. If the evidence is weak, Resolve says so.

## Present the product

Open the [eight-slide presentation](docs/Resolve.pdf) or use the [three-minute demo guide](docs/DEMO.md). With dependencies installed, PostgreSQL running and the frontend built, start the isolated demo from the repository root.

```sh
python demo.py
```

Open **http://localhost:8010** and choose **Open sample workspace**. This local launcher disables standalone signup and uses a disposable PostgreSQL schema. Use synthetic examples only. Stop with Ctrl+C. For a durable workspace use the regular server below.

## Explore incident intelligence

Open **Intelligence** for recurring patterns, the knowledge graph, source health and impact. The [reporting guide](docs/INTELLIGENCE.md) explains incident fingerprints, prior outcomes, forecast assumptions and routing. The [connector guide](docs/INTEGRATIONS.md) covers one-way imports, the optional operator bridge and monitoring webhooks.

## Start here to learn the code

| Follow a ticket | Open |
| --- | --- |
| Pick the next ticket | [Overview](frontend/src/overview.tsx) and [queue](frontend/src/tickets.tsx) |
| See the request and workspace checks | [API](backend/app.py) and [input validation](backend/schemas.py) |
| Find the stored sources and results | [PostgreSQL tables](backend/schema.sql) and [transactions](backend/db.py) |
| Index terms and narrow candidates | [Term index](backend/rag/index.py) |
| Publish and count verified fixes | [Review form](frontend/src/verified-fix.tsx) and [publication logic](backend/fixes.py) |
| Follow the investigation | [RAG walkthrough](docs/RAG.md) and [pipeline](backend/rag/pipeline.py) |
| See how citations reach the screen | [Evidence panel](frontend/src/evidence.tsx) |
| Compare incidents and changes | [Fingerprint and timeline](backend/intelligence.py) |
| Check how metrics are calculated | [Reports](backend/reports.py) |
| Follow an external alert | [Adapters](backend/connectors.py) and [bridge](backend/bridge.py) |
| Test a change to ranking | [Synthetic evaluation](backend/rag_eval.py) and [regression tests](tests/test_rag.py) |

## Try the workflow

1. Open the demo workspace or create an account and your own workspace.
2. Open a ticket and run an analysis. Inspect the source excerpts before applying a suggested step.
3. Record the outcome. Use **Share verified fix** to publish a reviewed solution and resolve the incident together, or change status without publishing.
4. Add a runbook, historical incident, or log excerpt to improve future retrieval. Try an unrelated issue to see how Resolve handles missing evidence.

Demo tickets, sources and identities are synthetic. Resolve uses its own Python ranking and extraction code. It quotes workspace sources and leaves every action to the operator. Keep this engine free of external and local LLMs, pretrained embeddings and inference services.

## Local development

Requires Python 3.12, Node.js 24 and PostgreSQL. If the root `.env` already contains a working `DATABASE_URL`, keep it. For a fresh install, use a PostgreSQL administrator to run `createuser --pwprompt resolve_app` and `createdb --owner=resolve_app resolve`. Copy the DATABASE_URL line from [.env.example](.env.example) to `.env` and replace the password placeholder with the URL-encoded password. The process environment takes precedence. Other settings are supplied through the server environment.

On startup, Resolve creates the tables in [backend/schema.sql](backend/schema.sql). See [backend/db.py](backend/db.py) for connections and transactions and [docs/RAG.md](docs/RAG.md) for the retrieval flow.

From the repository root:

```sh
python -m venv .venv
source .venv/bin/activate             # PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
uvicorn backend.app:app --reload --port 8000
```

In a second terminal:

```sh
cd frontend
npm ci
npm run dev
```

Open **http://localhost:5173**. Vite proxies `/api` to the backend. Data persists in PostgreSQL. To use synthetic sample data in a local build, set `RESOLVE_DEMO=1` before starting Uvicorn. Use new workspace registration for real data; never paste production secrets into tickets, logs, or documentation.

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

A new event returns `201`. Retrying the same `external_id` returns `200` and only the original ticket ID with `duplicate: true`. Include the source in the ID to avoid collisions with other senders. No third-party service is contacted by Resolve, and ticket creation does not run a fix automatically.

Workspace owners or admins can generate a single-use invitation for a teammate's exact email and choose a role. Invite links expire after 24 hours; send them privately to the intended person. Only owners can invite admins.

## Stage before inviting users

- Put an HTTPS reverse proxy in front of the service, set `RESOLVE_PUBLIC_ORIGIN` to the exact public origin, keep the Uvicorn port private, and leave demo off. The loopback HTTP exception is for local use only. Bootstrap the intended owner on a private or firewalled instance; leave `RESOLVE_SIGNUP=0` once it is created. That prevents new standalone workspaces while keeping invitation redemption available.
- Use a dedicated PostgreSQL database. Keep encrypted backups off-host and test restoration with `pg_dump -Fc` and `pg_restore` against a disposable database. Configure credentials via a PostgreSQL password file or secret manager.
- Writes currently serialize per schema through a PostgreSQL transaction lock to protect quota checks and intake deduplication. Load-test before increasing traffic.
- Route liveness to `/api/health` and readiness to `/api/ready`. Restrict access to shared staging, configure proxy request/rate limits and monitoring, and test onboarding, account isolation, and both evidence and abstention under HTTPS.
- Decide what tickets and logs the organization may ingest, how long to keep them, and who is permitted to see them. Don't share the PostgreSQL database or backups as demo files.

## Verification

Use a development DATABASE_URL with permission to create schemas. Each API and browser test creates and removes a unique test schema.

```sh
python -m unittest discover -s tests -p 'test*.py' -v
npm --prefix frontend run build
python -m playwright install chromium
python tests/e2e.py
```

The browser test starts a fresh production-mode service with an isolated PostgreSQL schema and the compiled SPA, checks core ticket/knowledge paths and a mobile viewport, and shuts the service down. Set `RESOLVE_CHROMIUM=/path/to/chromium` to use a system browser. CI repeats these checks. No deployment is triggered by CI.

Run the synthetic retrieval benchmark with `python -m backend.rag_eval`. These fixtures measure retrieval and abstention behavior; they are not evidence of performance on your team's tickets.

## Validate a pilot

Use an approved, de-identified JSON file outside version control. Run `python -m backend.evaluate private.json` locally. Each case sees only sources available before it opened. Include unsupported incidents with a null expected_id. Use the original source revision available at the time. The following example is synthetic.

```json
{
  "documents": [{"id":"db","title":"Postgres pool timeout","kind":"runbook","content":"Cause: Database pool exhaustion.\nResolution: Release idle connections.","available_at":"2026-01-01T00:00:00Z"}],
  "cases": [{"query":"PostgreSQL pool timeout","opened_at":"2026-02-01T00:00:00Z","expected_id":"db","baseline_minutes":35,"assisted_minutes":28}]
}
```

Have reviewers label expected sources before replay. Report supported hits, unsupported abstentions and incorrect recommendations separately. Optional paired durations must come from actual comparable observations. Median differences alone cannot establish causation. Keep the pilot sample, time window and limitations visible alongside any results.
