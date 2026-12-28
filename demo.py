"""Run a disposable, local-only Resolve demo with the compiled interface."""

import os
from pathlib import Path

import uvicorn

from backend.sandbox import isolated_database


def main():
    dist = Path(__file__).resolve().parent / "frontend" / "dist"
    if not (dist / "index.html").is_file():
        raise SystemExit("Build the UI first with npm --prefix frontend run build.")
    port = 8010
    origin = f"http://localhost:{port}"
    with isolated_database(demo=True) as database:
        os.environ.update(
            DATABASE_URL=database,
            RESOLVE_ENV="production",
            RESOLVE_PUBLIC_ORIGIN=origin,
            RESOLVE_STATIC_DIR=str(dist),
            RESOLVE_DEMO="1",
            RESOLVE_SIGNUP="0",
        )
        print(f"Open {origin} and choose Open sample workspace. Use synthetic data only.", flush=True)
        uvicorn.run("backend.app:app", host="127.0.0.1", port=port, proxy_headers=False)


if __name__ == "__main__":
    main()
