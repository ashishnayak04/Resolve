"""Validated API payloads. Strip human-facing fields, never alter passwords."""

from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, field_validator

Severity = Literal["low", "medium", "high", "critical"]
Status = Literal["open", "in_progress", "resolved", "closed"]
DocKind = Literal["runbook", "log", "incident", "guide"]
InviteRole = Literal["admin", "agent", "viewer"]
Rating = Literal["helpful", "not_helpful"]

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=160)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=12000)]
Assignee = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
Email = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=254)]
Source = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2048)]
Content = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=50000)]
Password = Annotated[str, StringConstraints(min_length=10, max_length=128)]


def normalize_email(value: str) -> str:
    result = value.casefold()
    if not re.fullmatch(r"[^\s@]{1,64}@[^\s@.]+(?:\.[^\s@.]+)+", result):
        raise ValueError("Enter a valid email address.")
    return result


class Login(BaseModel):
    email: Email
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]

    _email = field_validator("email")(normalize_email)


class Register(BaseModel):
    name: Name
    email: Email
    password: Password
    organization: Name | None = None
    invite_token: Annotated[str, StringConstraints(min_length=32, max_length=128)] | None = None

    _email = field_validator("email")(normalize_email)


class Invitation(BaseModel):
    email: Email
    role: InviteRole = "agent"

    _email = field_validator("email")(normalize_email)


class NewTicket(BaseModel):
    title: Title
    description: Description
    severity: Severity = "medium"
    status: Status = "open"
    assignee: Assignee | None = None

    @field_validator("assignee", mode="before")
    @classmethod
    def optional_assignee(cls, value):
        return None if isinstance(value, str) and not value.strip() else value


class IntakeTicket(NewTicket):
    external_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)] | None = None
    source: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160)] = ""


class UpdateTicket(BaseModel):
    title: Title | None = None
    description: Description | None = None
    severity: Severity | None = None
    status: Status | None = None
    assignee: Assignee | None = None

    @field_validator("assignee", mode="before")
    @classmethod
    def optional_assignee(cls, value):
        return None if isinstance(value, str) and not value.strip() else value


class NewNote(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]


class NewDocument(BaseModel):
    title: Title
    content: Content
    source: Source = ""
    kind: DocKind = "runbook"

    @field_validator("kind", mode="before")
    @classmethod
    def kind_aliases(cls, value):
        aliases = {
            "incident_report": "incident", "postmortem": "incident", "resolved_incident": "incident",
            "logs": "log", "docs": "guide", "documentation": "guide", "knowledge_base": "guide",
            "article": "guide", "other": "guide", "ticket": "incident", "note": "guide",
        }
        return aliases.get(value, value) if isinstance(value, str) else value


class Search(BaseModel):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=12000)]


class Feedback(BaseModel):
    rating: Rating
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""

    @field_validator("rating", mode="before")
    @classmethod
    def rating_aliases(cls, value):
        if value is True or value == "positive":
            return "helpful"
        if value is False or value == "negative":
            return "not_helpful"
        if isinstance(value, int) and 1 <= value <= 5:
            return "helpful" if value >= 4 else "not_helpful"
        return value


class WorkspaceUpdate(BaseModel):
    name: Name


class PublishFix(BaseModel):
    title: Title
    cause: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=280)]
    resolution: Annotated[str, StringConstraints(strip_whitespace=True, min_length=12, max_length=280)]
    verification: Annotated[str, StringConstraints(strip_whitespace=True, min_length=12, max_length=280)]
    verified: Literal[True]
    revision: Annotated[str, StringConstraints(min_length=1, max_length=64)]

    @field_validator("title", "cause", "resolution", "verification")
    @classmethod
    def single_line(cls, value):
        if len(value.splitlines()) != 1 or "\x00" in value:
            raise ValueError("Use one line per field.")
        return value

class Attempt(BaseModel):
    document_id: Title
    worked: bool
    minutes: Annotated[int, Field(ge=1, le=10080)]
    first_contact: bool = False
    environment: Literal["production", "staging", "development", "unknown"] = "unknown"


class IncidentEvent(BaseModel):
    category: Literal["deployment", "alert", "change", "cause", "recovery"]
    detail: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
    occurred_at: AwareDatetime

class Workflow(BaseModel):
    phrase: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    also: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    severity: Literal["", "low", "medium", "high", "critical"] = ""
    assign_to: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    escalate: bool = False
    notify: bool = False


Service = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[a-z0-9][a-z0-9_.-]{0,62}$")]


class Rules(BaseModel):
    dependencies: list[tuple[Service, Service]] = Field(default_factory=list, max_length=60)
    workflows: list[Workflow] = Field(default_factory=list, max_length=10)
    sla_hours: Annotated[int, Field(ge=1, le=8760)] = 24
    hourly_cost: Annotated[int, Field(ge=0, le=1000000)] = 0
    currency: Literal["INR", "USD", "EUR", "GBP"] = "INR"
    baseline_minutes: Annotated[int, Field(ge=0, le=10080)] = 0
    match: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    assign_to: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    escalate: bool = False
