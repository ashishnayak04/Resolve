# Resolve

[![Verify Resolve](https://github.com/ashishnayak04/Resolve/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ashishnayak04/Resolve/actions/workflows/ci.yml)

**Investigate support incidents with evidence from your own runbooks and past fixes.** Resolve ranks relevant passages, shows the source behind each suggested check and flags cases where the evidence is too weak. The retrieval engine runs locally in Python and PostgreSQL without an LLM or hosted inference API.

[Product demo](#product-demo) &nbsp; / &nbsp; [Local setup](#local-development) &nbsp; / &nbsp; [Retrieval architecture](docs/RAG.md) &nbsp; / &nbsp; [Operations](docs/OPERATIONS.md)

## Product demo

[![Resolve walkthrough showing a checkout outage, a cited Redis runbook, service dependencies and daily ticket activity](docs/media/walkthrough.gif)](https://github.com/ashishnayak04/Resolve/raw/refs/heads/main/docs/media/resolve.mp4)

**[Full-resolution video](https://github.com/ashishnayak04/Resolve/raw/refs/heads/main/docs/media/resolve.mp4)** &nbsp; 42 seconds, captioned MP4, synthetic data &nbsp; / &nbsp; [Demo guide](docs/DEMO.md) &nbsp; / &nbsp; [Presentation](docs/Resolve.pdf)

The walkthrough starts with a checkout failure after a deployment. An agent checks the cited Redis runbook, records recovery, traces downstream dependencies and reviews ticket activity.

## How teams use Resolve

| Task | Workflow |
| --- | --- |
| Triage | Receive tickets through the queue, webhooks or scheduled imports. Route new incidents by phrase and severity. |
| Investigate | Compare related incidents, inspect excerpts and follow links back to source documents. |
| Resolve | Record what worked, how long it took and whether the fix should become reusable guidance. |
| Prevent repeat incidents | Review recurring patterns, declared dependencies, overdue tickets and gaps in the knowledge base. |
| Measure outcomes | Explore daily activity, export CSV reports and compare recorded effort with explicit cost assumptions. |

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

### Run the sample workspace

With dependencies installed and PostgreSQL configured, run these commands from the repository root.

```sh
npm --prefix frontend run build
python demo.py
```

Open [localhost:8010](http://localhost:8010) and select **Open sample workspace**. The demo uses a disposable PostgreSQL schema with registration disabled. Use synthetic data only. Press Ctrl+C to stop it.

## Code map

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

## Documentation

- [Incident analysis and reporting](docs/INTELLIGENCE.md) covers routing, dependency paths, forecasts and metrics.
- [Integrations](docs/INTEGRATIONS.md) describes provider formats, import limits and scheduled polling.
- [Operations](docs/OPERATIONS.md) covers deployment, intake credentials, backups and staging checks.
- [Pilot evaluation](docs/PILOT.md) explains how to measure retrieval quality against historical cases.
- [Contributing](CONTRIBUTING.md) includes development conventions and verification commands.
