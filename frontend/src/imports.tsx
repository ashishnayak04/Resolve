import { useState } from 'react'
import { api, errorMessage } from './api'
import { ErrorBanner, Field, Icon } from './ui'

const providers = ['Jira','Zendesk','GitHub','Slack','Teams','Sentry','Grafana','Prometheus','Confluence','Notion']
type Preview = { title: string; description?: string; content?: string }
type Receipt = { id: string; kind: string; duplicate: boolean }

export function Imports() {
  const [provider, select] = useState('Jira')
  const [raw, setRaw] = useState('')
  const [preview, setPreview] = useState<Preview[]>([])
  const [saved, setSaved] = useState<Receipt[]>([])
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  function reset(value: string) {
    setRaw(value); setPreview([]); setSaved([]); setError('')
  }
  async function submit() {
    setPending(true); setError('')
    try {
      const body = JSON.parse(raw)
      const path = '/imports/' + provider.toLowerCase()
      if (!preview.length) {
        const rows = await api<Preview[]>(path, { method: 'POST', body })
        setPreview(rows)
        if (!rows.length) setError('No firing alerts in this notification.')
      } else {
        const receipts = await api<Receipt[]>(path + '?preview=false', { method: 'POST', body })
        reset(''); setSaved(receipts)
      }
    } catch (err) { setError(err instanceof SyntaxError ? 'Paste a valid JSON object.' : errorMessage(err)) }
    finally { setPending(false) }
  }
  return <section className="surface">
    <div className="surface-head"><div><h2>Integrations</h2><p>Review an external record before adding it to this workspace.</p></div><Icon name="upload" /></div>
    <div className="settings-body">
      <Field label="Import from"><select disabled={pending} value={provider} onChange={e => { select(e.target.value); reset('') }}>{providers.map(v => <option key={v}>{v}</option>)}</select></Field>
      <p className="muted">{['Notion','Confluence'].includes(provider) ? 'Import one page as a guide.' : ['Grafana','Prometheus'].includes(provider) ? 'Import an alert group or use the owner-configured webhook.' : 'Import a single issue, ticket or message as a new ticket.'} Existing external IDs are skipped. Remove secrets before preview.</p>
      <Field label="JSON payload"><textarea disabled={pending} value={raw} rows={4} onChange={e => reset(e.target.value)} placeholder="Paste the JSON object from the source service" /></Field>
      {preview.map((item,i) => <div key={i}><b>{item.title}</b><pre className="document-content">{item.description || item.content}</pre></div>)}
      <ErrorBanner message={error} />
      <div><button type="button" className="button primary" disabled={pending || !raw.trim()} onClick={() => void submit()}>{preview.length ? 'Confirm import' : 'Preview import'}</button></div>
      {saved.map((r,i) => <a key={i} className="text-button" href={'#/' + (r.kind === 'ticket' ? 'tickets/' : 'knowledge/') + r.id}>{r.duplicate ? 'Open existing ' : 'Open imported '}{r.kind} <Icon name="arrow" size={15} /></a>)}
    </div>
  </section>
}
