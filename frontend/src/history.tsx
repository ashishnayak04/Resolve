import { useState, type FormEvent } from 'react'
import { api, errorMessage, useResource } from './api'
import { ErrorBanner, Field, Loading, Modal } from './ui'
import { fullDate, type Ticket } from './types'

type History = {
  cause: string | null
  changes: { minutes_before: number; detail: string }[]
  anchor: string
  features: Record<string, string[]>
  similar: { id: string; title: string; status: string; score: number; shared: string[] }[]
  events: { category: string; actor: string; detail: string; occurred_at: string }[]
  attempts: { document_id: string; title: string; worked: boolean; minutes: number; first_contact: boolean; environment: string }[]
}

export function IncidentHistory({ ticket, canWrite }: { ticket: Ticket; canWrite: boolean }) {
  const path = '/tickets/' + ticket.id
  const history = useResource<History>(path + '/history?revision=' + encodeURIComponent(ticket.updated_at))
  const [mode, setMode] = useState<'timeline' | 'attempt' | null>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const source = ticket.diagnosis?.citations[0]
  const data = history.data
  const previous = data?.attempts.find(a => a.document_id === source?.id)
  function close() { if (!pending) { setError(''); setMode(null) } }
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const fields = Object.fromEntries(new FormData(e.currentTarget))
    setPending(true); setError('')
    try {
      const body = mode === 'timeline'
        ? { ...fields, occurred_at: new Date(String(fields.occurred_at)).toISOString() }
        : { ...fields, document_id: source?.id, minutes: Number(fields.minutes), worked: fields.worked === 'yes', first_contact: !!fields.first_contact }
      await api(path + '/' + mode, { method: 'POST', body })
      history.reload(); setMode(null)
    } catch (err) { setError(errorMessage(err)) } finally { setPending(false) }
  }
  return <section className="history">
    {canWrite && source && !ticket.diagnosis?.stale && !ticket.diagnosis?.abstained && !!ticket.diagnosis?.steps.length &&
      <div className="outcome-line"><span>{previous ? (previous.worked ? 'Worked' : 'Failed') + ' in ' + previous.minutes + ' min' : 'Tried the recommended fix?'}</span>
        <button className="text-button" onClick={() => setMode('attempt')}>{previous ? 'Edit outcome' : 'Record outcome'}</button></div>}
    <ErrorBanner message={history.error} retry={history.reload} />
    <details><summary>Incident DNA &middot; {data?.similar.length ?? 0} similar</summary>
      {!data ? <Loading label="Comparing incidents" /> : <>
        <p>Matching technical signals across tickets in this workspace. Similarity measures overlap, not cause.</p>
        {Object.entries(data.features).filter(([, values]) => values.length).map(([key, values]) =>
          <div className="feature-row" key={key}><b>{key}</b><span>{values.join(' / ')}</span></div>)}
        {data.similar.map(match => <a key={match.id} className="insight-row" href={'#/tickets/' + match.id}>
          <span>{match.title}<small>{match.shared.join(' / ')} &middot; {match.status.replace('_', ' ')}</small></span><b>{match.score}%</b>
        </a>)}
        {!data.similar.length && <p>No close matches yet.</p>}
      </>}
    </details>
    <details><summary>Incident timeline</summary>
      {canWrite && <button className="button secondary compact" onClick={() => setMode('timeline')}>Add event</button>}
      {data && <div className="cause-review">
        <b>Root cause review</b>
        <p>{data.cause || 'No confirmed cause recorded.'}</p>
        {data.changes.length > 0 && <><p>Changes in the 24 hours before {fullDate(data.anchor)}. Timing alone cannot confirm a cause.</p>
          {data.changes.map((change, index) => <p key={index}>{change.minutes_before} min earlier &middot; {change.detail}</p>)}</>}
      </div>}
      <ol className="event-track">{data?.events.map((item, i) => <li key={i}><small>{fullDate(item.occurred_at)} &middot; {item.actor}</small>
        <b>{item.category.replace(/^ticket\./, '').replaceAll('_', ' ')}</b><p>{item.detail}</p></li>)}</ol>
      {data?.attempts.map(a => <div key={a.document_id} className="feature-row"><b>{a.worked ? 'Worked' : 'Failed'}</b><span>{a.title} &middot; {a.minutes} min &middot; {a.environment}</span></div>)}
    </details>
    {mode && <Modal title={mode === 'timeline' ? 'Add incident event' : 'Record fix outcome'} onClose={close}>
      <form className="form-stack" onSubmit={event => void save(event)}>
        {mode === 'timeline' ? <>
          <Field label="Event type"><select name="category">{['deployment','alert','change','cause','recovery'].map(c => <option key={c} value={c}>{c === 'cause' ? 'Confirmed cause' : c}</option>)}</select></Field>
          <Field label="Local date and time"><input type="datetime-local" name="occurred_at" required /></Field>
          <Field label="What happened?"><textarea name="detail" required minLength={3} maxLength={500} /></Field>
        </> : <>
          <p>{source?.title}</p>
          <Field label="Did the fix work?"><select name="worked" defaultValue={previous ? previous.worked ? 'yes' : 'no' : ''} required><option value="" disabled>Select an outcome</option><option value="yes">Yes</option><option value="no">No</option></select></Field>
          <Field label="Minutes spent"><input name="minutes" type="number" min={1} max={10080} required defaultValue={previous?.minutes} /></Field>
          <Field label="Environment"><select name="environment" defaultValue={previous?.environment}>{['unknown','production','staging','development'].map(v => <option key={v}>{v}</option>)}</select></Field>
          <label className="confirm-fix"><input name="first_contact" type="checkbox" defaultChecked={previous?.first_contact} />Resolved on first contact</label>
          <small>One outcome per ticket and source. Editing replaces the previous result.</small>
        </>}
        <ErrorBanner message={error} />
        <button className="button primary" disabled={pending}>{mode === 'timeline' ? 'Save event' : 'Save outcome'}</button>
      </form>
    </Modal>}
  </section>
}
