import { useEffect, useState, type FormEvent } from 'react'
import { api, errorMessage, useResource } from './api'
import { Empty, ErrorBanner, Field, Icon, Loading, Modal, SeverityBadge, StatusBadge, type IconName } from './ui'
import { fullDate, initials, kindNames, severityNames, shortDate, statusNames, ticketRoute, type Dashboard, type Diagnosis, type Document, type Event, type Kind, type Severity, type Status, type Ticket } from './types'

function PageHead({ label, title, description, action }: { label: string; title: string; description: string; action?: React.ReactNode }) {
  return <header className="page-head"><div><p className="eyebrow">{label}</p><h1>{title}</h1><p className="page-description">{description}</p></div>{action}</header>
}

export function Overview({ newTicket, canWrite }: { newTicket: () => void; canWrite: boolean }) {
  const resource = useResource<Dashboard>('/dashboard')
  const d = resource.data
  const stats: { label: string; value: number; icon: IconName; href: string; caption: string }[] = d ? [
    { label: 'Open tickets', value: d.open, icon: 'tickets', href: '#/tickets?status=open', caption: 'Waiting for triage' },
    { label: 'In progress', value: d.in_progress, icon: 'activity', href: '#/tickets?status=in_progress', caption: 'Under investigation' },
    { label: 'Resolved', value: d.resolved, icon: 'check', href: '#/tickets?status=resolved', caption: 'Marked as resolved' },
    { label: 'Knowledge sources', value: d.documents, icon: 'book', href: '#/knowledge', caption: 'Available for retrieval' },
  ] : []
  return <div className="page-wrap">
    <PageHead label="WORKSPACE / OPERATIONS" title="Overview" description="Track support activity and pick up the next investigation." />
    <section className="overview-intro">
      <div><span className="eyebrow"><span className="accent-dot" /> EVIDENCE-LED SUPPORT</span><h2>Don’t just guess the root cause.</h2><p>Compare new issues with your own incident history, see the sources, and decide what to try next.</p><a className="button dark" href="#/tickets">Open ticket queue <Icon name="arrow" size={16} /></a></div>
      <div className="flow-graphic" aria-hidden="true"><div className="flow-line" /><div className="flow-node"><Icon name="tickets" size={21} /><span>CAPTURE</span></div><div className="flow-node"><Icon name="layers" size={21} /><span>RETRIEVE</span></div><div className="flow-node"><Icon name="target" size={21} /><span>VERIFY</span></div></div>
    </section>
    <ErrorBanner message={resource.error} retry={resource.reload} />
    {resource.pending && <Loading label="Loading workspace activity…" />}
    {d && <>
      <div className="metrics" aria-label="Workspace totals">{stats.map(stat => <a className="metric" key={stat.label} href={stat.href}><span><Icon name={stat.icon} size={16} /> {stat.label}</span><strong>{stat.value}</strong><small>{stat.caption}</small></a>)}</div>
      <div className="overview-body">
        <section className="surface recent"><div className="surface-head"><div><h2>Recent tickets</h2><p>Most recently updated in this workspace</p></div><a className="text-button" href="#/tickets">View queue <Icon name="arrow" size={14} /></a></div>
          {d.recent_tickets.length === 0 ? <Empty title="A clean queue" text="Create a ticket to start your first investigation." action={canWrite && <button className="button secondary" onClick={newTicket}>Create a ticket</button>} /> :
            <ul className="recent-list">{d.recent_tickets.map(ticket => <li key={ticket.id}><a href={ticketRoute(ticket)}><span className="list-title"><b>{ticket.title}</b><small>{shortDate(ticket.updated_at)}</small></span><SeverityBadge value={ticket.severity} /><StatusBadge value={ticket.status} /><Icon name="chevron" size={14} /></a></li>)}</ul>}
        </section>
        <section className="surface snapshot"><div className="surface-head"><div><h2>Severity breakdown</h2><p>All workspace tickets</p></div><Icon name="activity" size={17} /></div>
          <div className="severity-chart" aria-label="Ticket counts by severity">{(Object.keys(severityNames) as Severity[]).map(severity => {
            const count = d.by_severity?.[severity] ?? 0
            return <div className="bar-row" key={severity}><span>{severityNames[severity]}</span><div className="bar-track" aria-hidden="true"><span className={severity} style={{ width: Math.min(100, 100 * count / Math.max(1, d.total)) + '%' }} /></div><b>{count}</b></div>
          })}</div>
          <div className="snapshot-foot"><Icon name="target" size={16} /><span><b>{d.analyzed} of {d.total}</b> tickets investigated</span></div>
        </section>
      </div>
    </>}
  </div>
}

export function Tickets({ id, params, revision, newTicket, announce, canWrite }: { canWrite: boolean; id?: string; params: URLSearchParams; revision: number; newTicket: () => void; announce: (message: string) => void }) {
  const status = params.get('status') ?? ''
  const severity = params.get('severity') ?? ''
  const [query, setQuery] = useState('')
  const [committed, setCommitted] = useState('')
  const [page, setPage] = useState(0)
  const queryParams = new URLSearchParams({ limit: '50', offset: String(page * 50) })
  if (status) queryParams.set('status', status)
  if (severity) queryParams.set('severity', severity)
  if (committed) queryParams.set('q', committed)
  const list = useResource<Ticket[]>('/tickets?' + queryParams.toString())
  const [showQueue, setShowQueue] = useState(!id)
  const [focusZone, setFocusZone] = useState<'queue' | 'detail' | null>(null)
  useEffect(() => { setShowQueue(!id) }, [id])
  useEffect(() => {
    if (!focusZone || !matchMedia('(max-width: 610px)').matches) return
    const timer = window.setTimeout(() => document.querySelector<HTMLElement>(focusZone === 'queue' ? '#queue-title' : '#ticket-detail-region')?.focus({ preventScroll: true }), 30)
    return () => window.clearTimeout(timer)
  }, [focusZone, showQueue])
  useEffect(() => { if (revision) list.reload() }, [revision, list.reload])
  function filter(key: string, value: string) {
    setPage(0)
    const next = new URLSearchParams(params)
    if (value) next.set(key, value); else next.delete(key)
    location.hash = '#/tickets' + (id ? '/' + id : '') + (next.size ? '?' + next : '')
  }
  function clearFilters() { setPage(0); setQuery(''); setCommitted(''); location.hash = '#/tickets' + (id ? '/' + id : '') }
  const selected = id || (list.data?.length ? String(list.data[0].id) : undefined)
  return <div className="page-wrap ticket-page">
    <PageHead label="WORKSPACE / TRIAGE" title="Ticket queue" description="Triage, investigate, and resolve technical support issues." />
    <div className={'ticket-workspace' + (showQueue ? ' queue-visible' : ' detail-visible')}>
      <aside className="queue" aria-label="Tickets list">
        <div className="queue-top"><h2 id="queue-title" tabIndex={-1}>Tickets <small>{list.data?.length ?? '·'}</small></h2>{canWrite && <button type="button" className="icon-button" title="Create ticket" aria-label="Create ticket" onClick={newTicket}><Icon name="plus" /></button>}</div>
        <form className="search-field" role="search" onSubmit={event => { event.preventDefault(); setPage(0); setCommitted(query.trim()) }}><Icon name="search" size={16} /><input aria-label="Search tickets" placeholder="Find a ticket…" maxLength={160} value={query} onChange={event => { setQuery(event.target.value); if (!event.target.value) { setPage(0); setCommitted('') } }} /><button type="submit" className="sr-only">Search tickets</button></form>
        <div className="queue-filters"><select aria-label="Filter by status" value={status} onChange={event => filter('status', event.target.value)}><option value="">All statuses</option>{Object.entries(statusNames).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select><select aria-label="Filter by severity" value={severity} onChange={event => filter('severity', event.target.value)}><option value="">All severities</option>{Object.entries(severityNames).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></div>
        <ErrorBanner message={list.error} retry={list.reload} />
        {list.pending && <Loading label="Loading tickets…" />}
        {list.data && (list.data.length ? <ul className="queue-list">{list.data.map(ticket => <li key={ticket.id}><a aria-current={selected === String(ticket.id) ? 'true' : undefined} href={ticketRoute(ticket) + (params.size ? '?' + params : '')} onClick={() => { setShowQueue(false); setFocusZone('detail') }}><div className="queue-item-title"><b>{ticket.title}</b><time dateTime={ticket.updated_at}>{shortDate(ticket.updated_at)}</time></div><div className="queue-item-meta"><SeverityBadge value={ticket.severity} /><StatusBadge value={ticket.status} /></div></a></li>)}</ul> : <Empty title="No tickets found" text={status || severity || committed ? 'Try changing the filters or search query.' : 'Add a ticket to begin investigating.'} action={(status || severity || committed || canWrite) && <button className="button secondary compact" onClick={status || severity || committed ? clearFilters : newTicket}>{status || severity || committed ? 'Clear filters' : 'Create a ticket'}</button>} />)}
        {(page > 0 || (list.data?.length ?? 0) >= 50) && <div className="queue-pages"><button className="button secondary compact" disabled={page === 0} onClick={() => setPage(v => v - 1)}>Previous</button><span>Page {page + 1}</span><button className="button secondary compact" disabled={(list.data?.length ?? 0) < 50 || page >= 20} onClick={() => setPage(v => v + 1)}>Next</button></div>}
      </aside>
      <section className="ticket-main" id="ticket-detail-region" tabIndex={-1} aria-label="Ticket detail">
        <button className="button ghost mobile-queue-back" type="button" onClick={() => { setShowQueue(true); setFocusZone('queue') }}><Icon name="back" size={16} /> Back to queue</button>
        {selected ? <TicketDetail canWrite={canWrite} id={selected} key={selected} onUpdate={list.reload} announce={announce} /> : <Empty title="Select a ticket" text="Open a ticket from the queue to view its symptoms and evidence." icon="target" />}
      </section>
    </div>
  </div>
}

export function TicketForm({ ticket, onCancel, onSave }: { ticket?: Ticket; onCancel: () => void; onSave: (ticket: Ticket) => void }) {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setPending(true); setError('')
    const data = Object.fromEntries(new FormData(event.currentTarget))
    try { onSave(await api<Ticket>(ticket ? '/tickets/' + encodeURIComponent(ticket.id) : '/tickets', { method: ticket ? 'PATCH' : 'POST', body: { ...data, assignee: String(data.assignee).trim() || null } })) }
    catch (error) { setError(errorMessage(error)) }
    finally { setPending(false) }
  }
  return <form className="form-stack" onSubmit={event => void save(event)}>
    <ErrorBanner message={error} />
    <Field label="Ticket title"><input name="title" required minLength={3} maxLength={160} placeholder="Checkout API returns 503 after deployment" defaultValue={ticket?.title} /></Field>
    <Field label="Symptoms and context"><textarea name="description" required minLength={5} maxLength={12000} placeholder="What happened? Include the affected service, exact errors, and changes if known." rows={6} defaultValue={ticket?.description} /></Field>
    <div className="form-grid"><Field label="Severity"><select name="severity" defaultValue={ticket?.severity ?? 'medium'}>{Object.entries(severityNames).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></Field><Field label="Status"><select name="status" defaultValue={ticket?.status ?? 'open'}>{Object.entries(statusNames).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></Field></div>
    <Field label="Assignee"><input name="assignee" maxLength={120} placeholder="Optional" defaultValue={ticket?.assignee ?? ''} /></Field>
    <div className="modal-actions"><button type="button" className="button secondary" onClick={onCancel}>Cancel</button><button className="button primary" type="submit" disabled={pending}>{pending ? 'Saving…' : ticket ? 'Save changes' : 'Create ticket'}</button></div>
  </form>
}

function TicketDetail({ id, onUpdate, announce, canWrite }: { canWrite: boolean; id: string; onUpdate: () => void; announce: (message: string) => void }) {
  const path = '/tickets/' + encodeURIComponent(id)
  const resource = useResource<Ticket>(path)
  const [override, setOverride] = useState<Ticket | undefined>(undefined)
  const [edit, setEdit] = useState(false)
  const [diagnosis, setDiagnosis] = useState<Diagnosis>()
  const [analyzing, setAnalyzing] = useState(false)
  const [analysisError, setAnalysisError] = useState('')
  const [note, setNote] = useState('')
  const [noteError, setNoteError] = useState('')
  const [notePending, setNotePending] = useState(false)
  const [changeError, setChangeError] = useState('')
  const [changing, setChanging] = useState(false)
  const [feedback, setFeedback] = useState<'helpful' | 'not_helpful' | null>(null)
  const [feedbackSent, setFeedbackSent] = useState<boolean | null>(null)
  const [feedbackPending, setFeedbackPending] = useState(false)
  const [feedbackError, setFeedbackError] = useState('')
  const ticket = override ?? resource.data
  if (!ticket) return resource.error ? <ErrorBanner message={resource.error} retry={resource.reload} /> : <Loading label="Opening ticket…" />
  const evidence = diagnosis ?? ticket.diagnosis
  const alreadyRated = feedbackSent ?? Boolean(ticket.feedback)
  async function analyze() {
    setAnalyzing(true); setAnalysisError('')
    try {
      const result = await api<Diagnosis>(path + '/analyze', { method: 'POST' })
      setDiagnosis(result); setFeedbackSent(false); onUpdate(); announce(result.abstained ? 'Investigation complete: insufficient evidence.' : 'Investigation complete.')
    } catch (error) { setAnalysisError(errorMessage(error)) } finally { setAnalyzing(false) }
  }
  async function changeStatus(status: Status) {
    setChanging(true); setChangeError('')
    try { setOverride(await api<Ticket>(path, { method: 'PATCH', body: { status } })); onUpdate(); announce('Status updated.') }
    catch (error) { setChangeError(errorMessage(error)) } finally { setChanging(false) }
  }
  async function addNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!note.trim()) return
    setNotePending(true); setNoteError('')
    try {
      await api(path + '/notes', { method: 'POST', body: { text: note.trim() } })
      setNote(''); setOverride(await api<Ticket>(path)); setDiagnosis(undefined); setFeedbackSent(null); onUpdate(); announce('Note added.')
    } catch (error) { setNoteError(errorMessage(error)) } finally { setNotePending(false) }
  }
  async function sendFeedback(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!feedback) return
    const comment = String(new FormData(event.currentTarget).get('comment') ?? '').trim()
    setFeedbackPending(true); setFeedbackError('')
    try { await api(path + '/feedback', { method: 'POST', body: { rating: feedback, comment } }); setFeedback(null); setFeedbackSent(true); announce('Feedback saved.') }
    catch (error) { setFeedbackError(errorMessage(error)) } finally { setFeedbackPending(false) }
  }
  return <article className="ticket-detail">
    <header className="ticket-heading"><div className="ticket-title-row"><p className="eyebrow">TICKET / {String(ticket.id).slice(0, 8).toUpperCase()}</p>{canWrite && <button className="button secondary compact" type="button" onClick={() => setEdit(true)}><Icon name="edit" size={15} /> Edit</button>}</div><h2>{ticket.title}</h2><div className="ticket-meta"><SeverityBadge value={ticket.severity} /><StatusBadge value={ticket.status} /><span><Icon name="clock" size={14} /> {fullDate(ticket.created_at)}</span></div></header>
    <div className="ticket-context">
      <div><h3>Symptoms and context</h3><p className="preserve">{ticket.description}</p></div>
      <div className="ticket-properties"><Field label="Status"><select disabled={changing || !canWrite} value={ticket.status} onChange={event => void changeStatus(event.target.value as Status)}>{Object.entries(statusNames).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></Field><div className="property"><span>Assignee</span><div>{ticket.assignee ? <><span className="avatar tiny">{initials(ticket.assignee)}</span> {ticket.assignee}</> : 'Unassigned'}</div></div></div>
    </div>
    <ErrorBanner message={changeError} />
    <section className="investigation">
      <header className="section-head"><div><p className="eyebrow">EVIDENCE WORKBENCH</p><h3>Investigation</h3></div>{canWrite && <button type="button" className="button primary" disabled={analyzing} onClick={() => void analyze()}><Icon name={evidence ? 'refresh' : 'target'} size={17} /> {analyzing ? 'Investigating…' : evidence ? 'Run again' : 'Run investigation'}</button>}</header>
      <ErrorBanner message={analysisError} />
      {analyzing ? <Loading label="Checking workspace evidence…" /> : evidence ? <>
        <Evidence result={evidence} />{canWrite && <div className="feedback"><span>{alreadyRated ? 'Feedback recorded.' : 'Was this investigation useful?'}</span>{!alreadyRated && <div><button className="button secondary compact" onClick={() => setFeedback('helpful')}>Helpful</button><button className="button secondary compact" onClick={() => setFeedback('not_helpful')}>Not helpful</button></div>}</div>}
      </> : <div className="investigation-empty"><Icon name="layers" size={27} /><div><b>No evidence gathered yet</b><p>Check the reported symptoms against your workspace’s runbooks, logs, and previously resolved incidents.</p></div></div>}
    </section>
    <section className="notes">
      <div className="section-head"><div><p className="eyebrow">HANDOFF</p><h3>Team notes</h3></div></div>
      <ul className="notes-list">{(ticket.notes ?? []).map(item => <li key={item.id}><span className="avatar">{initials(item.author ?? '')}</span><div><b>{item.author}</b><time dateTime={item.created_at}>{shortDate(item.created_at)}</time><p className="preserve">{item.text}</p></div></li>)}</ul>
      {!(ticket.notes ?? []).length && <p className="muted">No notes yet. Record what you verified or what the next person should check.</p>}
      {canWrite && <form className="form-stack" onSubmit={event => void addNote(event)}><ErrorBanner message={noteError} /><Field label="New note"><textarea value={note} onChange={event => setNote(event.target.value)} rows={3} required maxLength={5000} placeholder="Add observations, tests, or next steps…" /></Field><div><button className="button secondary" type="submit" disabled={!note.trim() || notePending}>{notePending ? 'Adding…' : 'Add note'}</button></div></form>}
    </section>
    {edit && <Modal title="Edit ticket" onClose={() => setEdit(false)}><TicketForm ticket={ticket} onCancel={() => setEdit(false)} onSave={next => { setOverride(next); setDiagnosis(undefined); setFeedbackSent(null); setEdit(false); onUpdate(); announce('Ticket updated.') }} /></Modal>}
    {feedback && <Modal title="Investigation feedback" description={feedback === 'helpful' ? 'Tell us what helped, if you’d like.' : 'What was missing, irrelevant, or incorrect?'} onClose={() => { setFeedback(null); setFeedbackError('') }}><form className="form-stack" onSubmit={event => void sendFeedback(event)}><ErrorBanner message={feedbackError} /><Field label="Comment (optional)"><textarea name="comment" rows={4} maxLength={2000} /></Field><div className="modal-actions"><button className="button secondary" type="button" onClick={() => setFeedback(null)}>Cancel</button><button className="button primary" type="submit" disabled={feedbackPending}>{feedbackPending ? 'Saving…' : 'Save feedback'}</button></div></form></Modal>}
  </article>
}

function Evidence({ result, onNavigate }: { result: Diagnosis; onNavigate?: () => void }) {
  const [expanded, setExpanded] = useState<Set<number>>(new Set())
  const strength = Math.max(0, Math.min(100, Math.round(result.confidence * 100)))
  return <div className="evidence">
    {result.stale && <div className="stale-state" role="status"><Icon name="clock" size={15} /><span><b>New notes since this investigation.</b> Run it again to include them.</span></div>}
    <div className={'answer-state ' + (result.abstained ? 'abstained' : 'grounded')}><Icon name={result.abstained ? 'warn' : 'target'} size={18} /><div><b>{result.abstained ? 'Insufficient evidence' : 'Evidence found'}</b><p>{result.abstained ? 'Verify the symptoms or add matching sources before acting.' : 'Review the cited evidence before taking action.'}</p></div><span className="mode-label" title={result.mode.replace(/[_-]/g, ' ')}>{result.mode.includes('local-model-assisted') || result.mode.includes('llm') ? 'MODEL + SOURCES' : 'WORKSPACE EVIDENCE'}</span></div>
    <div className="evidence-body">
      <div>
        <h4>{result.abstained ? 'What we could verify' : 'Finding'}</h4><p className="preserve result-answer">{result.answer}</p>
        {!result.abstained && <div className="signal"><span>Retrieval signal</span><meter min={0} max={100} value={strength} aria-label="Retrieval signal" /><b>{strength}/100</b><small>Evidence match strength, not a correctness probability.</small></div>}
        {result.steps?.length > 0 && <div className="next-steps"><h4>Suggested next checks</h4><ol>{result.steps.map((step, index) => <li key={index}>{step}</li>)}</ol></div>}
      </div>
      <div className="sources-column"><h4>Sources <small>{result.citations?.length ?? 0}</small></h4>{!result.citations?.length ? <p className="muted">No matching sources to cite. {result.abstained && <a onClick={onNavigate} className="text-button" href="#/knowledge">Review sources <Icon name="arrow" size={13} /></a>}</p> : <ul className="citations">{result.citations.map((citation, index) => {
        const open = expanded.has(index)
        return <li key={index}><button type="button" className="citation-toggle" aria-expanded={open} onClick={() => setExpanded(prev => { const next = new Set(prev); if (next.has(index)) next.delete(index); else next.add(index); return next })}><span className="citation-id">[{index + 1}]</span><span><b>{citation.title}</b><small>{citation.source || 'Workspace knowledge'}</small></span><Icon name="chevron" size={14} className={open ? 'expanded' : ''} /></button>{open && <div className="citation-content"><blockquote>{citation.excerpt}</blockquote><a href={'#/knowledge/' + encodeURIComponent(citation.id)} className="text-button" onClick={onNavigate}>Open full source <Icon name="arrow" size={14} /></a></div>}</li>
      })}</ul>}</div>
    </div>
  </div>
}

export function EvidenceSearch({ onNavigate }: { onNavigate: () => void }) {
  const [input, setInput] = useState('')
  const [error, setError] = useState('')
  const [result, setResult] = useState<Diagnosis>()
  const [pending, setPending] = useState(false)
  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!input.trim()) return
    setPending(true); setError(''); setResult(undefined)
    try { setResult(await api<Diagnosis>('/search', { method: 'POST', body: { query: input.trim() } })) }
    catch (error) { setError(errorMessage(error)) } finally { setPending(false) }
  }
  return <div className="search-dialog"><form onSubmit={event => void search(event)} className="search-dialog-form">
    <input type="search" value={input} onChange={event => setInput(event.target.value)} placeholder="e.g. Checkout 503 after deploy" aria-label="Evidence search query" required maxLength={12000} autoFocus />
    <button type="submit" className="button primary" disabled={pending || !input.trim()}><Icon name="search" size={17} /> Search</button>
  </form>
  <ErrorBanner message={error} />{pending && <Loading label="Searching sources…" />}{result && <Evidence result={result} onNavigate={onNavigate} />}</div>
}

export function Knowledge({ id, announce, onSearch, canWrite }: { canWrite: boolean; id?: string; announce: (message: string) => void; onSearch: () => void }) {
  const resource = useResource<Omit<Document, 'content'>[]>('/documents?summary=true')
  const detail = useResource<Document>(id ? '/documents/' + id : null)
  const [adding, setAdding] = useState(false)
  const [removing, setRemoving] = useState(false)
  const [deletePending, setDeletePending] = useState(false)
  const [deleteError, setDeleteError] = useState('')
  const [query, setQuery] = useState('')
  const [kind, setKind] = useState('')
  const docs = resource.data?.filter(item => (!kind || item.kind === kind) && (!query.trim() || [item.title, item.source].some(value => value?.toLowerCase().includes(query.trim().toLowerCase()))))
  async function remove() {
    if (!id) return
    setDeletePending(true); setDeleteError('')
    try { await api('/documents/' + id, { method: 'DELETE' }); setRemoving(false); location.hash = '#/knowledge'; resource.reload(); announce('Source deleted.') }
    catch (error) { setDeleteError(errorMessage(error)) } finally { setDeletePending(false) }
  }
  return <div className="page-wrap">
    <PageHead label="WORKSPACE / EVIDENCE" title="Knowledge base" description="Maintain the sources Resolve uses to investigate tickets." action={<div className="header-actions"><button className="button secondary" onClick={onSearch}><Icon name="search" size={16} /> Search evidence</button>{canWrite && <button className="button primary" onClick={() => setAdding(true)}><Icon name="plus" size={16} /> Add source</button>}</div>} />
    <section className={'knowledge-workspace surface' + (id ? ' source-open' : '')}>
      <div className="source-list">
        <div className="surface-head"><div><h2>Workspace sources</h2><p>Only sources from this workspace appear here.</p></div><Icon name="layers" size={20} /></div>
        <div className="source-filters"><div className="search-field"><Icon name="search" size={16} /><input aria-label="Filter sources" value={query} onChange={event => setQuery(event.target.value)} placeholder="Filter by title or source…" /></div><select aria-label="Filter source type" value={kind} onChange={event => setKind(event.target.value)}><option value="">All types</option>{Object.entries(kindNames).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></div>
        <ErrorBanner message={resource.error} retry={resource.reload} />
        {resource.pending && <Loading label="Loading sources…" />}
        {docs && (docs.length ? <ul className="document-list">{docs.map(doc => <li key={doc.id}><a href={'#/knowledge/' + encodeURIComponent(doc.id)} aria-current={id === encodeURIComponent(doc.id) ? 'true' : undefined}><span className="doc-icon"><Icon name="file" size={18} /></span><span className="list-title"><b>{doc.title}</b><small>{doc.source || 'Workspace source'} · {shortDate(doc.created_at)}</small></span><span className="pill doc-kind">{kindNames[doc.kind] ?? doc.kind}</span><Icon name="chevron" size={15} /></a></li>)}</ul> : <Empty title={query || kind ? 'No matching sources' : 'No sources yet'} text={query || kind ? 'Change the filter to see more results.' : 'Add a runbook, a resolved incident, or a log excerpt.'} icon="book" action={query || kind ? <button className="button secondary compact" onClick={() => { setQuery(''); setKind('') }}>Clear filters</button> : canWrite && <button className="button secondary compact" onClick={() => setAdding(true)}>Add source</button>} />)}
      </div>
      {id && <section className="source-detail" aria-label="Source detail"><a href="#/knowledge" className="button ghost compact"><Icon name="back" size={16} /> Back to sources</a>{detail.pending && <Loading label="Loading source…" />}<ErrorBanner message={detail.error} retry={detail.reload} />{detail.data && <><h2>{detail.data.title}</h2><div className="source-detail-meta"><span className="pill doc-kind">{kindNames[detail.data.kind] ?? detail.data.kind}</span><span>{fullDate(detail.data.created_at)}</span></div>{detail.data.source && <p className="source-location"><b>Source:</b> {detail.data.source}</p>}<pre className="document-content">{detail.data.content}</pre>{canWrite && <button className="button danger" onClick={() => setRemoving(true)}><Icon name="trash" size={16} /> Delete source</button>}</>}</section>}
    </section>
    {adding && <Modal title="Add knowledge source" description="Paste a verified source or import a plain-text file. Remove credentials and personal details before saving." onClose={() => setAdding(false)}><DocumentForm onCancel={() => setAdding(false)} onSave={doc => { setAdding(false); resource.reload(); location.hash = '#/knowledge/' + encodeURIComponent(doc.id); announce('Source added.') }} /></Modal>}
    {removing && <Modal title="Delete this source?" description="It will be removed from the knowledge base and future investigations. This cannot be undone." onClose={() => { setRemoving(false); setDeleteError('') }}><ErrorBanner message={deleteError} /><div className="modal-actions"><button className="button secondary" onClick={() => setRemoving(false)}>Cancel</button><button className="button danger filled" disabled={deletePending} onClick={() => void remove()}>{deletePending ? 'Deleting…' : 'Delete'}</button></div></Modal>}
  </div>
}

function DocumentForm({ onCancel, onSave }: { onCancel: () => void; onSave: (doc: Document) => void }) {
  const [content, setContent] = useState('')
  const [title, setTitle] = useState('')
  const [error, setError] = useState('')
  const [pending, setPending] = useState(false)
  const [importing, setImporting] = useState(false)
  async function read(file: File | undefined) {
    if (!file) return
    setError(''); setImporting(true)
    try {
      if (!/\.(txt|md|log|json|csv)$/i.test(file.name) || file.size > 200000) throw new Error('Choose a .txt, .md, .log, .json, or .csv file under 200 KB.')
      const value = await file.text()
      if (value.includes('\u0000')) throw new Error('This file is not plain text.')
      if (value.length < 10 || value.length > 50000) throw new Error('Source text must be 10 to 50,000 characters.')
      setContent(value); if (!title) setTitle(file.name.replace(/\.[^.]+$/, '').slice(0, 160))
    } catch (error) { setError(errorMessage(error)) } finally { setImporting(false) }
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setPending(true); setError('')
    const data = new FormData(event.currentTarget)
    try { onSave(await api<Document>('/documents', { method: 'POST', body: { title: title.trim(), content: content.trim(), source: String(data.get('source') ?? '').trim(), kind: data.get('kind') } })) }
    catch (error) { setError(errorMessage(error)) } finally { setPending(false) }
  }
  return <form className="form-stack" onSubmit={event => void save(event)}>
    <ErrorBanner message={error} /><Field label="Source title"><input name="title" value={title} onChange={event => setTitle(event.target.value)} required minLength={3} maxLength={160} placeholder="Checkout API recovery runbook" /></Field>
    <div className="form-grid"><Field label="Type"><select name="kind" defaultValue="runbook">{Object.entries(kindNames).map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></Field><Field label="Source reference"><input name="source" maxLength={500} placeholder="Optional URL or reference ID" /></Field></div>
    <label className="upload-field"><Icon name="upload" size={16} /><span>{importing ? 'Reading file…' : 'Import a text file'}</span><input type="file" aria-label="Import a text file" accept=".txt,.md,.log,.json,.csv,text/plain" onChange={event => { const file = event.target.files?.[0]; event.target.value = ''; void read(file) }} /></label>
    <Field label="Source content" note={content.length.toLocaleString() + ' / 50,000 characters'}><textarea name="content" rows={8} required minLength={10} maxLength={50000} value={content} onChange={event => setContent(event.target.value)} placeholder="Paste the runbook, incident write-up, or relevant log excerpt…" /></Field>
    <div className="modal-actions"><button className="button secondary" type="button" onClick={onCancel}>Cancel</button><button className="button primary" type="submit" disabled={pending || importing}>{pending ? 'Adding…' : 'Add source'}</button></div>
  </form>
}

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
