import { useResource } from './api'
import { Empty, ErrorBanner, Icon, Loading, PageHead } from './ui'
import { fullDate, type Event } from './types'

const actions: Record<string, string> = {
  create_ticket: 'Created a ticket', update_ticket: 'Updated a ticket', add_note: 'Added a note',
  analyze_ticket: 'Investigated a ticket', create_document: 'Added a source', delete_document: 'Deleted a source',
  feedback: 'Recorded feedback', register: 'Created the workspace', login: 'Signed in',
}
function titleCase(value: string) {
  const text = value.replace(/[._-]+/g, ' ').trim()
  return text.charAt(0).toUpperCase() + text.slice(1)
}
export function Audit() {
  const resource = useResource<Event[]>('/audit')
  return <div className="page-wrap"><PageHead label="WORKSPACE / HISTORY" title="Activity log" description="Review meaningful changes in your support workspace." action={<button className="button secondary" type="button" onClick={resource.reload}><Icon name="refresh" size={17} /> Refresh</button>} />
    <section className="surface"><div className="surface-head"><div><h2>Workspace activity</h2><p>Ticket, investigation, and source changes</p></div><Icon name="shield" size={18} /></div><ErrorBanner message={resource.error} retry={resource.reload} />
    {resource.pending && <Loading label="Loading activity…" />}
    {resource.data && (resource.data.length ? <ul className="audit-list">{resource.data.map(event => <li key={event.id}><div className="event-icon"><Icon name={event.entity_type === 'document' ? 'file' : event.entity_type === 'ticket' ? 'tickets' : 'activity'} size={18} /></div><div className="event-body"><b>{actions[event.action] ?? titleCase(event.action)}</b><span>{event.actor || 'System'} · {titleCase(event.entity_type)}</span>{event.detail && <small>{typeof event.detail === 'string' ? event.detail : Object.entries(event.detail).filter(([, v]) => ['number', 'string', 'boolean'].includes(typeof v)).map(([k, v]) => titleCase(k) + ': ' + String(v)).join(' · ')}</small>}</div><time dateTime={event.created_at}>{fullDate(event.created_at)}</time></li>)}</ul> : <Empty title="No activity yet" text="Workspace changes will appear here as you work." icon="activity" />)}</section>
  </div>
}
