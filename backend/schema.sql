CREATE TABLE IF NOT EXISTS organizations (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    is_demo INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0,1)),
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT,
    role TEXT NOT NULL CHECK (role IN ('owner','admin','agent','viewer')),
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_users_org ON users(organization_id);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_sessions_expires ON sessions(expires_at);
CREATE INDEX IF NOT EXISTS ix_sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS invitations (
    token_hash TEXT PRIMARY KEY,
    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin','agent','viewer')),
    expires_at BIGINT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_invites_org ON invitations(organization_id);
CREATE TABLE IF NOT EXISTS tickets (
    id TEXT PRIMARY KEY,
    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    severity TEXT NOT NULL CHECK(severity IN ('low','medium','high','critical')),
    status TEXT NOT NULL CHECK(status IN ('open','in_progress','resolved','closed')),
    assignee TEXT,
    diagnosis TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_tickets_org_updated ON tickets(organization_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS ix_tickets_org_status ON tickets(organization_id, status);
CREATE TABLE IF NOT EXISTS notes (
    id TEXT PRIMARY KEY,
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    author_user_id TEXT NOT NULL REFERENCES users(id) DEFERRABLE INITIALLY DEFERRED,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_notes_ticket_time ON notes(ticket_id, created_at);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL CHECK(kind IN ('runbook','log','incident','guide')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_documents_org_created ON documents(organization_id, created_at DESC);
CREATE TABLE IF NOT EXISTS feedback (
    id TEXT PRIMARY KEY,
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) DEFERRABLE INITIALLY DEFERRED,
    rating TEXT NOT NULL CHECK(rating IN ('helpful','not_helpful')),
    comment TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(ticket_id,user_id)
);
CREATE TABLE IF NOT EXISTS audit_events (
    id TEXT PRIMARY KEY,
    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    actor_user_id TEXT NOT NULL REFERENCES users(id) DEFERRABLE INITIALLY DEFERRED,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_audit_org_time ON audit_events(organization_id, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_audit_entity ON audit_events(organization_id, entity_type, entity_id, created_at);
CREATE TABLE IF NOT EXISTS intake_tokens (
    organization_id TEXT PRIMARY KEY REFERENCES organizations(id) ON DELETE CASCADE,
    token_hash TEXT UNIQUE NOT NULL,
    created_by TEXT NOT NULL REFERENCES users(id) DEFERRABLE INITIALLY DEFERRED,
    created_at TEXT NOT NULL,
    last_used_at TEXT
);
CREATE TABLE IF NOT EXISTS intake_events (
    organization_id TEXT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    external_id TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT '',
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    PRIMARY KEY (organization_id,external_id)
);
CREATE TABLE IF NOT EXISTS auth_limits (
    key TEXT PRIMARY KEY,
    attempts INTEGER NOT NULL,
    window_end BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_auth_limits_expiry ON auth_limits(window_end);

-- Publication and reuse are separate from the mutable ticket and its investigation.
CREATE TABLE IF NOT EXISTS verified_fixes (
    ticket_id TEXT PRIMARY KEY REFERENCES tickets(id) ON DELETE CASCADE,
    document_id TEXT UNIQUE NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    published_by TEXT NOT NULL REFERENCES users(id) DEFERRABLE INITIALLY DEFERRED,
    published_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fix_citations (
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    document_id TEXT NOT NULL REFERENCES verified_fixes(document_id) ON DELETE CASCADE,
    first_cited_at TEXT NOT NULL,
    PRIMARY KEY(ticket_id, document_id)
);
CREATE INDEX IF NOT EXISTS ix_fix_citations_doc ON fix_citations(document_id);

CREATE TABLE IF NOT EXISTS document_terms (
    document_id TEXT PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
    terms TEXT[] NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_document_terms ON document_terms USING GIN(terms);

ALTER TABLE tickets ADD COLUMN IF NOT EXISTS resolved_at TEXT;
CREATE TABLE IF NOT EXISTS attempts (
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    worked BOOLEAN NOT NULL,
    minutes INTEGER NOT NULL CHECK(minutes BETWEEN 1 AND 10080),
    first_contact BOOLEAN NOT NULL,
    environment TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    PRIMARY KEY(ticket_id, document_id)
);
CREATE INDEX IF NOT EXISTS ix_attempts_source ON attempts(document_id);
CREATE TABLE IF NOT EXISTS incident_events (
    id TEXT PRIMARY KEY,
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    detail TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    actor TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_incident_time ON incident_events(ticket_id, occurred_at);

CREATE TABLE IF NOT EXISTS workspace_rules (
    organization_id TEXT PRIMARY KEY REFERENCES organizations(id) ON DELETE CASCADE,
    settings JSONB NOT NULL
);

ALTER TABLE tickets ADD COLUMN IF NOT EXISTS rule_alert BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE intake_events ADD COLUMN IF NOT EXISTS sync_digest TEXT;
