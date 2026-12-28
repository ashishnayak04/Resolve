# Contributing to Resolve

Start with [local development](README.md#local-development). Work on a focused branch and describe the user-visible change, how you tested it and any migration steps in your pull request.

## Engineering conventions

- Keep retrieval deterministic and local. Add a matching case and a counterexample for ranking changes.
- Scope queries to the workspace. For permission changes, test both allowed and denied requests.
- Test schema upgrades against existing data and run initialization twice.
- Use synthetic fixtures and screenshots. Keep credentials, customer exports and local environments out of Git.
- Check keyboard navigation and mobile layout for interface changes.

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
