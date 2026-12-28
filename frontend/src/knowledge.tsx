import { useState, type FormEvent } from 'react'
import { api, errorMessage, useResource } from './api'
import { Empty, ErrorBanner, Field, Icon, Loading, Modal, PageHead } from './ui'
import { fullDate, kindNames, shortDate, type Document } from './types'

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
      {id && <section className="source-detail" aria-label="Source detail"><a href="#/knowledge" className="button ghost compact"><Icon name="back" size={16} /> Back to sources</a>{detail.pending && <Loading label="Loading source…" />}<ErrorBanner message={detail.error} retry={detail.reload} />{detail.data && <><h2>{detail.data.title}</h2><div className="source-detail-meta"><span className="pill doc-kind">{kindNames[detail.data.kind] ?? detail.data.kind}</span><span>{fullDate(detail.data.created_at)}</span></div>{detail.data.source && <p className="source-location"><b>Source:</b> {detail.data.source}</p>}{detail.data.origin_ticket && <a className="text-button" href={'#/tickets/' + detail.data.origin_ticket}>Verified by {detail.data.verified_by} &middot; Open original ticket <Icon name="arrow" size={14} /></a>}<pre className="document-content">{detail.data.content}</pre>{canWrite && <button className="button danger" onClick={() => setRemoving(true)}><Icon name="trash" size={16} /> Delete source</button>}</>}</section>}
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
