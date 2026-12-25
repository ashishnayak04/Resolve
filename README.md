# Resolve

Resolve is an evidence-first workspace for technical support teams. Start with a ticket, retrieve relevant runbooks and previous incidents from your own knowledge base, and review a proposed resolution with its sources before acting. If the evidence is weak, Resolve says so.

## Try the workflow

1. Open the demo workspace or create an account and your own workspace.
2. Open a ticket and run an analysis. Inspect the source excerpts before applying a suggested step.
3. Record the outcome, add a note, and mark the ticket resolved when verified.
4. Add a runbook, historical incident, or log excerpt to improve future retrieval. Try an unrelated issue to see how Resolve handles missing evidence.

Demo tickets, sources and identities are synthetic. The default analysis runs locally with no API key, paid inference, or source uploads. It retrieves and extracts evidence; it is not a hosted language model and does not execute a fix for you.

## Local development

Requires Python 3.12 and Node.js 24. From the repository root:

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

Open **http://localhost:5173**. Vite proxies `/api` to the backend. Data persists at `data/resolve.sqlite3` unless `RESOLVE_DB` is set. To use synthetic sample data in a local build, set `RESOLVE_DEMO=1` before starting Uvicorn. Use new workspace registration for real data; never paste production secrets into tickets, logs, or documentation.

## Production-style local run

Docker Compose builds the SPA and serves it and the API on the same origin. It starts the app as an unprivileged user, binds to loopback by default, and persists SQLite in a named volume.

```sh
# Private loopback bootstrap: temporarily enable account registration.
RESOLVE_SIGNUP=1 docker compose up --build -d
curl -fsS http://localhost:8000/api/ready
# Open http://localhost:8000
```

Once you create the owner account, run `docker compose up -d` to restore the default closed signup policy. For a **private local demo only**, start with `RESOLVE_DEMO=1 docker compose up --build -d`. Routine `docker compose down` preserves data; **`docker compose down -v` deletes it**.

Without Docker, build with `npm --prefix frontend ci && npm --prefix frontend run build`, then run the same entry point:

```sh
RESOLVE_ENV=production \
RESOLVE_SIGNUP=1 \
RESOLVE_PUBLIC_ORIGIN=http://localhost:8000 \
RESOLVE_STATIC_DIR="$PWD/frontend/dist" \
uvicorn backend.app:app --host 127.0.0.1 --port 8000 --workers 1
```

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

A new event returns `201`. Retrying the same `external_id` returns `200` and the original ticket with `duplicate: true`. Include the source in the ID to avoid collisions with other senders. No third-party service is contacted by Resolve, and ticket creation does not run a fix automatically.

Workspace owners or admins can generate a single-use invitation for a teammate's exact email and choose a role. Invite links expire after 24 hours; send them privately to the intended person. Only owners can invite admins.

## Stage before inviting users

- Put an HTTPS reverse proxy in front of the service, set `RESOLVE_PUBLIC_ORIGIN` to the exact public origin, keep the container's internal port private, and leave demo off. The loopback HTTP exception is for local use only. Bootstrap the intended owner on a private or firewalled instance; leave `RESOLVE_SIGNUP=0` once it is created. That prevents new standalone workspaces while keeping invitation redemption available.
- Use a persistent disk and a single application instance. SQLite WAL is not designed for several replicas sharing a network volume. Choose a server database before horizontal scaling.
- Make a backup through SQLite's online backup API; do not copy the live database file without accounting for its WAL. Back up off-host and restore into a disposable instance before relying on it. Restoring into production requires an outage and a known-good snapshot.
- Route liveness to `/api/health` and readiness to `/api/ready`. Restrict access to shared staging, configure proxy request/rate limits and monitoring, and test onboarding, account isolation, and both evidence and abstention under HTTPS.
- Decide what tickets and logs the organization may ingest, how long to keep them, and who is permitted to see them. Don't share the SQLite volume or backups as demo files. Model integration is opt-in and local; review what ticket and source data you permit it to process.

For online backup from a Compose deployment, run this command directly on the host. The output is a complete SQLite backup to protect like the production database:

```sh
umask 077
docker compose exec -T resolve python - <<'PY' > resolve-backup.sqlite3
import os, shutil, sqlite3, sys, tempfile
from contextlib import closing
from pathlib import Path

database = Path(os.environ["RESOLVE_DB"]).resolve()
source = database.as_uri() + "?mode=ro"
with tempfile.TemporaryDirectory(dir=database.parent) as folder:
    snapshot = Path(folder) / "snapshot.sqlite3"
    with closing(sqlite3.connect(source, uri=True)) as src:
        with closing(sqlite3.connect(snapshot)) as dst:
            src.backup(dst)
    with snapshot.open("rb") as frozen:
        shutil.copyfileobj(frozen, sys.stdout.buffer)
PY
```

## Verification

```sh
python -m unittest discover -s tests -p 'test*.py' -v
npm --prefix frontend run build
python -m playwright install chromium
python tests/e2e.py
```

The browser test starts a fresh production-mode service with an isolated SQLite database and the compiled SPA, checks core ticket/knowledge paths and a mobile viewport, and shuts the service down. Set `RESOLVE_CHROMIUM=/path/to/chromium` to use a system browser. CI repeats these checks and builds and probes the container. No deployment is triggered by CI.

Run the synthetic retrieval benchmark with `python -m backend.rag_eval`. These fixtures measure retrieval and abstention behavior; they are not evidence of performance on your team's tickets.

To try local inference, run the app directly on the same machine as your local model server. Set `RESOLVE_LOCAL_MODEL_URL` and `RESOLVE_LOCAL_MODEL` to its loopback address and an already installed compatible model. Optional embeddings use `onnxruntime` and `tokenizers` with compatible local `model.onnx` and `tokenizer.json` files in the folder set by `RESOLVE_EMBEDDING_MODEL`. The stock container intentionally ships neither model weights nor an inference server. Read [the retrieval and evaluation notes](docs/RAG.md) for scoring, benchmark fixtures, and model configuration.
