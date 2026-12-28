import { useState, type FormEvent } from 'react'
import { api, errorMessage } from './api'
import { ErrorBanner, Field, Icon, Modal } from './ui'
import { ticketRoute, type Ticket } from './types'

const sample = {
  title: 'USB barcode scanner disconnects on tablet SCAN_PWR_07',
  cause: 'The tablet power profile suspends the USB barcode scanner after 17 minutes.',
  resolution: 'Restore the approved USB power profile for the warehouse tablet.',
  verification: 'Confirm that the scanner stays connected through a 20-minute scan test.',
}

type Props = {
  ticket: Ticket
  demo: boolean
  canWrite: boolean
  onPublished: (ticket: Ticket) => void
}

export function VerifiedFix({ ticket, demo, canWrite, onPublished }: Props) {
  const [open, setOpen] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  const [draft, setDraft] = useState({ title: ticket.title, cause: '', resolution: '', verification: '' })
  const example = demo && ticket.title === 'Barcode scanner disconnects only on tablet' && ticket.description.includes('SCAN_PWR_07')
  const active = ticket.status === 'open' || ticket.status === 'in_progress'
  function close() { if (!pending) { setOpen(false); setError('') } }
  async function publish(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (pending) return
    setPending(true); setError('')
    try {
      const saved = await api<Ticket>('/tickets/' + encodeURIComponent(ticket.id) + '/fix', {
        method: 'POST', body: { ...draft, verified: true, revision: ticket.updated_at },
      })
      setOpen(false); onPublished(saved)
    } catch (err) { setError(errorMessage(err)) } finally { setPending(false) }
  }
  async function repeat() {
    setPending(true); setError('')
    try {
      const next = await api<Ticket>('/tickets', { method: 'POST', body: {
        title: 'Second tablet reports SCAN_PWR_07',
        description: 'A USB barcode scanner disconnects on another warehouse tablet after 17 minutes.',
        severity: 'medium',
      } })
      location.hash = ticketRoute(next)
    } catch (err) { setError(errorMessage(err)) } finally { setPending(false) }
  }
  if (ticket.fix_id) return <section className="fix-panel">
    <div><h3><Icon name="check" size={17} /> Verified fix published</h3>
      <a className="text-button" href={'#/knowledge/' + ticket.fix_id}>View published fix <Icon name="arrow" size={14} /></a>
    </div>
    {example && canWrite && <button className="button primary" disabled={pending} onClick={() => void repeat()}>Create repeat incident</button>}
    <ErrorBanner message={error} />
  </section>
  if (!canWrite) return null
  return <section className="fix-panel">
    <div><h3><Icon name="book" size={17} /> Found a fix?</h3><p>Save the verified steps for the next person.</p></div>
    <button className="button secondary" onClick={() => { setDraft({ ...draft, title: ticket.title }); setOpen(true) }}>Share verified fix</button>
    {open && <Modal title="Share a verified fix" description="These four fields will be visible to your workspace. Remove credentials and customer details. Ticket notes stay on the ticket." onClose={close}>
      <form className="form-stack" onSubmit={event => void publish(event)}>
        {example && <button className="button secondary" type="button" onClick={() => setDraft(sample)}>Fill sample fix</button>}
        <Field label="Searchable title"><input required minLength={3} maxLength={160} value={draft.title} onChange={e => setDraft({ ...draft, title: e.target.value })} /></Field>
        <Field label="Confirmed cause"><textarea required minLength={5} maxLength={280} rows={2} placeholder="What caused the issue?" value={draft.cause} onChange={e => setDraft({ ...draft, cause: e.target.value })} /></Field>
        <Field label="Resolution" note="Write a single instruction, such as Restore the approved configuration."><textarea required minLength={12} maxLength={280} rows={2} value={draft.resolution} onChange={e => setDraft({ ...draft, resolution: e.target.value })} /></Field>
        <Field label="Verification" note="Describe a check another engineer can repeat."><textarea required minLength={12} maxLength={280} rows={2} value={draft.verification} onChange={e => setDraft({ ...draft, verification: e.target.value })} /></Field>
        <label className="confirm-fix"><input type="checkbox" required />I verified this fix and reviewed the text for sensitive data.</label>
        <ErrorBanner message={error} />
        <div className="modal-actions"><button className="button secondary" type="button" disabled={pending} onClick={close}>Cancel</button><button className="button primary" disabled={pending}>{pending ? 'Publishing...' : active ? 'Resolve and publish' : 'Publish fix'}</button></div>
      </form>
    </Modal>}
  </section>
}
