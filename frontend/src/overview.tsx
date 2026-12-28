import { useResource } from './api'
import { Empty, ErrorBanner, Icon, Loading, SeverityBadge, Signal, StatusBadge, type IconName } from './ui'
import { severityNames, shortDate, statusNames, ticketRoute, type Dashboard, type Severity } from './types'

export function Overview({ newTicket, canWrite, demo }: { demo: boolean; newTicket: () => void; canWrite: boolean }) {
  const resource = useResource<Dashboard>('/dashboard')
  const d = resource.data
  const next = d?.next_ticket
  const example = demo && d?.recent_tickets.find(t => t.title === 'Barcode scanner disconnects only on tablet')
  const stats: { label: string; value: number; icon: IconName; href: string; caption: string }[] = d ? [
    { label: 'Open tickets', value: d.open, icon: 'tickets', href: '#/tickets?status=open', caption: 'Waiting for triage' },
    { label: 'In progress', value: d.in_progress, icon: 'activity', href: '#/tickets?status=in_progress', caption: 'Under investigation' },
    { label: 'Resolved', value: d.resolved, icon: 'check', href: '#/tickets?status=resolved', caption: 'Resolution recorded' },
    { label: 'Knowledge sources', value: d.documents, icon: 'book', href: '#/knowledge', caption: 'Runbooks, logs and guides' },
  ] : []
  return <div className="page-wrap">
    <header className="overview-heading">
      <h1>Overview</h1>
      <button className="text-button" onClick={resource.reload} disabled={resource.pending}><Icon name="refresh" size={15} />Refresh</button>
    </header>
    <ErrorBanner message={resource.error} retry={resource.reload} />
    {resource.pending && <Loading label="Loading workspace activity…" />}
    {d && <>
      {!!d.surges.length && <a className="surge-alert" href="#/intelligence"><Icon name="warn" size={18} />
        <span><b>Repeat incident surge</b> &middot; {d.surges[0]}{d.surges.length > 1 && ' and ' + (d.surges.length - 1) + ' more'}</span>
        <span>Review patterns &rarr;</span></a>}
      <section className="priority">
        <Signal />
        <div>
          <span className="eyebrow">{next ? 'NEXT IN QUEUE' : d.total ? 'UP TO DATE' : 'GET STARTED'}</span>
          <h2>{next?.title ?? (d.total ? 'No active tickets' : d.documents || !canWrite ? 'Your knowledge base' : 'Build your knowledge base')}</h2>
          {next ? <>
            <p>{severityNames[next.severity]} priority &middot; {statusNames[next.status]} &middot; {next.assignee || 'Unassigned'}</p>
            <a className="button" href={ticketRoute(next)}>Open ticket <Icon name="arrow" size={16} /></a>
          </> : <>
            <p>{d.total ? 'Every ticket is resolved or closed.' : d.documents || !canWrite ? 'Browse the sources available for investigations.' : 'Add a runbook or past incident so investigations can cite your sources.'}</p>
            <a className="button" href="#/knowledge">Browse knowledge <Icon name="arrow" size={16} /></a>
          </>}
        </div>
      </section>
      <div className="metrics" aria-label="Workspace totals">{stats.map(stat => <a className="metric" key={stat.label} href={stat.href}><span><Icon name={stat.icon} size={16} /> {stat.label}</span><strong>{stat.value}</strong><small>{stat.caption}</small></a>)}</div>
      <div className="overview-body">
        <section className="surface recent"><div className="surface-head"><div><h2>Recent tickets</h2><p>Sorted by last update</p></div><a className="text-button" href="#/tickets">View queue <Icon name="arrow" size={14} /></a></div>
          {d.recent_tickets.length === 0 ? <Empty title="A clean queue" text={canWrite ? 'Create a ticket to start your first investigation.' : 'New tickets will appear here.'} action={canWrite && <button className="button secondary" onClick={newTicket}>Create a ticket</button>} /> :
            <ul className="recent-list">{d.recent_tickets.map(ticket => <li key={ticket.id}><a href={ticketRoute(ticket)}><span className="list-title"><b>{ticket.title}</b><small>{shortDate(ticket.updated_at)}</small></span><SeverityBadge value={ticket.severity} /><StatusBadge value={ticket.status} /><Icon name="chevron" size={14} /></a></li>)}</ul>}
        </section>
        <div className="overview-insights">
        <section className="surface fix-counts">
          <h2>Verified fixes</h2>
          <div><span><strong>{d.fixes.published}</strong>Published</span><span><strong>{d.fixes.cited_tickets}</strong>Other tickets citing a fix</span></div>
          {example && !d.fixes.published ? <a href={ticketRoute(example)} className="text-button">Try the scanner case <Icon name="arrow" size={14} /></a> :
            <a href="#/knowledge" className="text-button">Browse knowledge <Icon name="arrow" size={14} /></a>}
        </section>
        <section className="surface snapshot"><div className="surface-head"><div><h2>Severity breakdown</h2><p>All workspace tickets</p></div><Icon name="activity" size={17} /></div>
          <div className="severity-chart" aria-label="Ticket counts by severity">{(Object.keys(severityNames) as Severity[]).map(severity => {
            const count = d.by_severity?.[severity] ?? 0
            return <div className="bar-row" key={severity}><span>{severityNames[severity]}</span><div className="bar-track" aria-hidden="true"><span className={severity} style={{ width: Math.min(100, 100 * count / Math.max(1, d.total)) + '%' }} /></div><b>{count}</b></div>
          })}</div>
          <div className="snapshot-foot"><Icon name="target" size={16} /><span><b>{d.analyzed} of {d.total}</b> tickets investigated</span></div>
        </section>
        </div>
      </div>
    </>}
  </div>
}
