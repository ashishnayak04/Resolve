# One-way integrations

Workspace administrators can open **Settings → Integrations**, select a provider, paste one JSON object and preview the extracted text. Remove sensitive data before previewing. Confirm to create a ticket or a guide. Existing external IDs are skipped. This workflow does not send changes back to the provider. The website stores no provider access tokens.

| Provider | Supported input |
| --- | --- |
| [Jira](https://developer.atlassian.com/cloud/jira/platform/webhooks/) | Issue or issue event with key and fields.summary. Plain text or structured description. |
| Zendesk | Ticket or ticket wrapper containing id, subject and description. |
| GitHub | Issue or issue wrapper containing id, title and body. |
| [Slack](https://docs.slack.dev/reference/events/message/) | One message or event with ts and text. |
| [Microsoft Teams](https://learn.microsoft.com/en-us/graph/api/resources/chatmessage) | Graph chat message with id and body.content. |
| [Sentry](https://docs.sentry.io/integrations/integration-platform/webhooks/issues/) | Issue object or data.issue with id, title and optional culprit. |
| [Grafana](https://grafana.com/docs/grafana/latest/alerting/configure-notifications/template-notifications/reference/) and [Prometheus Alertmanager](https://prometheus.io/docs/alerting/latest/configuration/) | Webhook with up to 50 alerts. Each needs labels.alertname and startsAt. Resolved notifications are skipped. |
| [Confluence](https://developer.atlassian.com/cloud/confluence/rest/v2/api-group-page/) | One page with title, id and body.storage.value. Markup becomes plain text. |
| Notion | A flat block-children response with results and rich_text. Nested and partial pages are rejected. Supply title and id for stable identification. |

Use one provider account or namespace per workspace. A provider and record ID identify a ticket. The same ID in two separate source accounts for the same provider could collide. A changed external record does not overwrite existing work. Page source IDs identify guides. Missing IDs on page imports use a content hash.

## Monitoring webhooks

The owner of a regular workspace can generate a scoped intake token in Settings. Use HTTPS, an Authorization header with `Bearer <token>` and JSON at either endpoint.

- `POST /api/intake/alerts/grafana`
- `POST /api/intake/alerts/prometheus`

Resolve uses fingerprint or sorted labels plus the start time to recognize a retry. Each accepted firing alert creates one ticket. A malformed group is rejected as a unit. The token cannot read original ticket content or import knowledge. Choose a trusted relay for services that cannot send bearer headers. Never expose the token in client code or URLs.

## Optional local bridge

Run `python -m backend.bridge jira --file event.json` from the repository root to inspect a local fixture. Use lowercase provider names. Output may contain private text.

For an authenticated pull, set **RESOLVE_PROVIDER_URL** to an approved provider GET endpoint and **RESOLVE_PROVIDER_AUTH** to its complete Authorization header value in a private shell. For Notion also set **NOTION_VERSION** to the version used by the integration. Use a read-only credential scoped to the selected data. The CLI refuses redirects and requires HTTPS outside loopback. Review the URL before supplying credentials.

Run `python -m backend.bridge jira` to preview a single response. The bridge reads one page of up to 50 records and 1 MB. Jira issues, Zendesk tickets, Slack messages, Teams value, Confluence results and plain JSON arrays are supported. Use provider-side filters to select only intended records. This is a one-shot transfer with no background polling or automatic pagination.

To forward tickets, set **RESOLVE_BASE_URL** to the trusted Resolve origin and **RESOLVE_INTAKE_TOKEN** to its scoped token, then explicitly add `--submit`. If a batch stops midway, retry with the same IDs. Knowledge pages must be reviewed in Settings using the original page JSON. Authentication, provider permissions and payload variants need a live customer pilot. Tests use synthetic fixtures and simulated provider responses.

## Scheduled ticket feed

A trusted operator can run `python -m backend.sync github` on the server for one pull. Add `--interval 60` to keep polling. Use a single worker and feed per provider per workspace. Configure the worker environment with the same DATABASE_URL as Resolve, RESOLVE_SYNC_ORG from Workspace members in Settings, RESOLVE_PROVIDER_URL for a narrowly filtered read-only feed and RESOLVE_PROVIDER_AUTH for the full authorization header. Keep credentials outside the repository. Stop the process to stop polling.

The worker supports the eight ticket adapters. Confluence and Notion still require manual document review. Each request reads one page up to 1 MB and 50 tickets. Use a feed with stable IDs and a window large enough to cover changes between pulls. There is no pagination, write-back or deletion propagation. A failed batch rolls back and scheduled retries back off. Watch the process output for counts and failures.

The worker records intake under the workspace owner. Only open tickets created by this worker can receive title and description changes, which clear the previous diagnosis. A local text edit or a record from another intake path yields a conflict. In-progress and finished tickets are protected. Assignment, severity, notes and status stay under local control. The HTTP intake token retains its original permissions.
