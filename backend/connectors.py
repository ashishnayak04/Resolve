"""One-way, plain-text adapters for trusted exports and monitoring notifications."""

from hashlib import sha256
from html.parser import HTMLParser
import json

from .rag.retrieval import sanitize_evidence
from .schemas import IntakeTicket, NewDocument

PROVIDERS = ("jira", "zendesk", "github", "slack", "teams", "sentry", "grafana", "prometheus", "confluence", "notion")


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def plain(value):
    if not isinstance(value, str):
        raise ValueError
    parser = Text()
    parser.feed(value)
    parser.close()
    return "\n".join(parser.parts)


def rich_text(value, depth=0):
    if depth > 15:
        raise ValueError
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(rich_text(item, depth + 1) for item in value)
    if isinstance(value, dict):
        return value.get("plain_text") or value.get("text") or rich_text(value.get("content", []), depth + 1)
    return ""


def clean(value):
    if not isinstance(value, str) or "\x00" in value:
        raise ValueError
    return sanitize_evidence(value)


def ticket(provider, key, title, body, severity="medium"):
    title = clean(title)
    description = clean(body or title)
    external = sha256(str(key or (title + "\n" + description)).encode()).hexdigest()
    return IntakeTicket(title=title[:160], description=description, external_id=provider + ":" + external,
                        source=provider, severity=severity if severity in ("low","medium","high","critical") else "medium")


def convert(provider, data):
    if provider in ("grafana", "prometheus"):
        alerts = data["alerts"]
        if not isinstance(alerts, list) or not 1 <= len(alerts) <= 50:
            raise ValueError
        results = []
        for a in alerts:
            if a.get("status") == "resolved":
                continue
            labels = a["labels"]
            annotations = a.get("annotations", {})
            key = (a.get("fingerprint") or json.dumps(labels, sort_keys=True)) + "/" + a["startsAt"]
            body = "\n".join([annotations.get("summary", ""), annotations.get("description", ""),
                              *(f"{k}={v}" for k, v in sorted(labels.items()))])
            results.append(ticket(provider, key, labels["alertname"], body, labels.get("severity")))
        return results
    if provider == "jira":
        item = data.get("issue", data)
        fields = item["fields"]
        return [ticket(provider, item["key"], fields["summary"], rich_text(fields.get("description")))]
    if provider == "github":
        item = data.get("issue", data)
        return [ticket(provider, item["id"], item["title"], item.get("body"))]
    if provider == "zendesk":
        item = data.get("ticket", data)
        return [ticket(provider, item["id"], item["subject"], item.get("description"))]
    if provider == "sentry":
        item = data.get("data", data).get("issue", data)
        return [ticket(provider, item["id"], item["title"], item.get("culprit") or item["title"], "high")]
    if provider == "slack":
        item = data.get("event", data)
        return [ticket(provider, item["ts"], item["text"].splitlines()[0], item["text"])]
    if provider == "teams":
        text = plain(data["body"]["content"])
        return [ticket(provider, data["id"], data.get("subject") or text.strip().splitlines()[0], text)]
    if provider == "confluence":
        content = plain(data["body"]["storage"]["value"])
    elif provider == "notion":
        if data.get("has_more") or any(b.get("has_children") for b in data["results"]):
            raise ValueError
        content = "\n".join(rich_text(b[b["type"]]["rich_text"]) for b in data["results"])
    else:
        raise ValueError
    cleaned = clean(content)
    key = data.get("id") or sha256(cleaned.encode()).hexdigest()
    return [NewDocument(title=clean(data.get("title") or "Notion page"), content=cleaned,
                        source=f"{provider}:{key}", kind="guide")]
