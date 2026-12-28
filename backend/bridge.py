"""Operator-run, one-way provider bridge. No provider credentials enter the website."""

import argparse
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .connectors import convert, PROVIDERS
from .schemas import NewDocument


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(url, authorization, *, data=None, version=None):
    dest = urlsplit(url)
    if not dest.hostname or dest.username or dest.password or dest.fragment:
        raise ValueError
    if dest.scheme != "https" and not (dest.scheme == "http" and dest.hostname in ("localhost", "127.0.0.1", "::1")):
        raise ValueError
    headers = {"Authorization": authorization, "Accept": "application/json"}
    if version:
        headers["Notion-Version"] = version
    if data is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(data).encode()
    with build_opener(NoRedirects()).open(Request(url, data=data, headers=headers), timeout=15) as response:
        body = response.read(1_000_001)
        if len(body) > 1_000_000:
            raise ValueError
        return json.loads(body)


def records(provider, body):
    if provider == "notion":
        return [body]
    if isinstance(body, list):
        return body
    for name in {"jira": ["issues"], "zendesk": ["tickets"], "slack": ["messages"],
                 "teams": ["value"], "confluence": ["results"]}.get(provider, []):
        if isinstance(body.get(name), list):
            return body[name]
    return [body]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("provider", choices=PROVIDERS)
    parser.add_argument("--file", type=Path, help="Read a local JSON export instead of a provider URL.")
    parser.add_argument("--submit", action="store_true", help="Forward tickets to the configured Resolve intake.")
    args = parser.parse_args()
    if args.file:
        if args.file.stat().st_size > 1_000_000:
            raise SystemExit("Export exceeds 1 MB.")
        body = json.loads(args.file.read_text(encoding="utf-8-sig"))
    else:
        body = request(os.environ["RESOLVE_PROVIDER_URL"], os.environ["RESOLVE_PROVIDER_AUTH"],
                       version=os.environ["NOTION_VERSION"] if args.provider == "notion" else None)
    batch = records(args.provider, body)
    if len(batch) > 50:
        raise SystemExit("Use one page of up to 50 records.")
    items = [item for row in batch for item in convert(args.provider, row)]
    if not args.submit:
        for item in items:
            print(json.dumps(item.model_dump(), ensure_ascii=True))
        return
    if len(items) > 50 or any(isinstance(item, NewDocument) for item in items):
        raise SystemExit("Submit at most 50 tickets. Review knowledge pages through Settings.")
    base = os.environ["RESOLVE_BASE_URL"].rstrip("/")
    if urlsplit(base).query:
        raise ValueError
    for item in items:
        result = request(base + "/api/intake/tickets", "Bearer " + os.environ["RESOLVE_INTAKE_TOKEN"],
                         data=item.model_dump())
        print("Skipped duplicate" if result["duplicate"] else "Created ticket", result["id"])


if __name__ == "__main__":
    try:
        main()
    except HTTPError as exc:
        raise SystemExit(f"Provider or intake returned HTTP {exc.code}. Check access and the configured URL.") from None
    except (OSError, AttributeError, KeyError, IndexError, TypeError, ValueError, RecursionError):
        raise SystemExit("Bridge failed. Check the API URL, authorization, response format and size.") from None
