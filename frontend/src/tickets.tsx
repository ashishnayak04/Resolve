import { useEffect, useState, type FormEvent } from 'react'
import { api, errorMessage, useResource } from './api'
import { Empty, ErrorBanner, Field, Icon, Loading, Modal, SeverityBadge, StatusBadge, PageHead } from './ui'
import { fullDate, initials, severityNames, shortDate, statusNames, ticketRoute, type Diagnosis, type Severity, type Status, type Ticket } from './types'
import { IncidentHistory } from './history'
import { VerifiedFix } from './verified-fix'
import { Evidence } from './evidence'

export function Tickets({ demo, id, params, revision, newTicket, announce, canWrite }: { demo: boolean; canWrite: boolean; id?: string; params: URLSearchParams; revision: number; newTicket: () => void; announce: (message: string) => void }) {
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
        {selected ? <TicketDetail demo={demo} canWrite={canWrite} id={selected} key={selected} onUpdate={list.reload} announce={announce} /> : <Empty title="Select a ticket" text="Open a ticket from the queue to view its symptoms and evidence." icon="target" />}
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

function TicketDetail({ demo, id, onUpdate, announce, canWrite }: { demo: boolean; canWrite: boolean; id: string; onUpdate: () => void; announce: (message: string) => void }) {
  const path = '/tickets/' + encodeURIComponent(id)
  const resource = useResource<Ticket>(path)
  const [override, setOverride] = useState<Ticket | undefined>(undefined)
  const [edit, setEdit] = useState(false)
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
  const evidence = ticket.diagnosis
  const alreadyRated = feedbackSent ?? Boolean(ticket.feedback)
  async function analyze() {
    setAnalyzing(true); setAnalysisError('')
    try {
      const result = await api<Diagnosis>(path + '/analyze', { method: 'POST' })
      setOverride(await api<Ticket>(path)); setFeedbackSent(false); onUpdate(); announce(result.abstained ? 'Investigation complete: insufficient evidence.' : 'Investigation complete.')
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
      setNote(''); setOverride(await api<Ticket>(path)); setFeedbackSent(null); onUpdate(); announce('Note added.')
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
    <IncidentHistory ticket={ticket} canWrite={canWrite} />
    {!analyzing && <VerifiedFix ticket={ticket} canWrite={canWrite} demo={demo} onPublished={next => {
      setOverride(next); onUpdate(); announce('Verified fix added to the knowledge base.')
    }} />}
    <section className="notes">
      <div className="section-head"><div><p className="eyebrow">HANDOFF</p><h3>Team notes</h3></div></div>
      <ul className="notes-list">{(ticket.notes ?? []).map(item => <li key={item.id}><span className="avatar">{initials(item.author ?? '')}</span><div><b>{item.author}</b><time dateTime={item.created_at}>{shortDate(item.created_at)}</time><p className="preserve">{item.text}</p></div></li>)}</ul>
      {!(ticket.notes ?? []).length && <p className="muted">No notes yet. Record what you verified or what the next person should check.</p>}
      {canWrite && <form className="form-stack" onSubmit={event => void addNote(event)}><ErrorBanner message={noteError} /><Field label="New note"><textarea value={note} onChange={event => setNote(event.target.value)} rows={3} required maxLength={4000} placeholder="Add observations, tests, or next steps…" /></Field><div><button className="button secondary" type="submit" disabled={!note.trim() || notePending}>{notePending ? 'Adding…' : 'Add note'}</button></div></form>}
    </section>
    {edit && <Modal title="Edit ticket" onClose={() => setEdit(false)}><TicketForm ticket={ticket} onCancel={() => setEdit(false)} onSave={next => { setOverride(next); setFeedbackSent(null); setEdit(false); onUpdate(); announce('Ticket updated.') }} /></Modal>}
    {feedback && <Modal title="Investigation feedback" description={feedback === 'helpful' ? 'Tell us what helped, if you’d like.' : 'What was missing, irrelevant, or incorrect?'} onClose={() => { setFeedback(null); setFeedbackError('') }}><form className="form-stack" onSubmit={event => void sendFeedback(event)}><ErrorBanner message={feedbackError} /><Field label="Comment (optional)"><textarea name="comment" rows={4} maxLength={2000} /></Field><div className="modal-actions"><button className="button secondary" type="button" onClick={() => setFeedback(null)}>Cancel</button><button className="button primary" type="submit" disabled={feedbackPending}>{feedbackPending ? 'Saving…' : 'Save feedback'}</button></div></form></Modal>}
  </article>
}
