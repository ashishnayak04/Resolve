import { useState, type FormEvent } from 'react'
import { api, errorMessage } from './api'
import { ErrorBanner, Icon, Loading } from './ui'
import { type Diagnosis } from './types'

export function Evidence({ result, onNavigate }: { result: Diagnosis; onNavigate?: () => void }) {
  const [expanded, setExpanded] = useState<Set<number>>(new Set())
  const strength = Math.max(0, Math.min(100, Math.round(result.confidence * 100)))
  return <div className="evidence">
    {result.stale && <div className="stale-state" role="status"><Icon name="clock" size={15} /><span><b>New notes since this investigation.</b> Run it again to include them.</span></div>}
    <div className={'answer-state ' + (result.abstained ? 'abstained' : 'grounded')}><Icon name={result.abstained ? 'warn' : 'target'} size={18} /><div><b>{result.abstained ? 'Insufficient evidence' : 'Evidence found'}</b><p>{result.abstained ? 'Verify the symptoms or add matching sources before acting.' : 'Review the cited evidence before taking action.'}</p></div><span className="mode-label">WORKSPACE EVIDENCE</span></div>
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
