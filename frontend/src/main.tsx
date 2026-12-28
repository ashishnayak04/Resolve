import { StrictMode, useEffect, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import { api, ApiError, errorMessage, useResource } from './api'
import { Icon, Mark, Signal, ErrorBanner, Field, Loading, Modal, type IconName } from './ui'
import { Intelligence } from './intelligence'
import { Audit } from './audit'
import { EvidenceSearch } from './evidence'
import { Knowledge } from './knowledge'
import { Tickets, TicketForm } from './tickets'
import { Overview } from './overview'
import { WorkspaceSettings } from './settings'
import { initials, ticketRoute, type User } from './types'
import './styles.css'

type Page = 'overview' | 'tickets' | 'knowledge' | 'intelligence' | 'audit' | 'settings'
const nav: { page: Page; label: string; icon: IconName }[] = [
  { page: 'overview', label: 'Overview', icon: 'overview' },
  { page: 'tickets', label: 'Ticket queue', icon: 'tickets' },
  { page: 'knowledge', label: 'Knowledge base', icon: 'book' },
  { page: 'intelligence', label: 'Intelligence', icon: 'layers' },
  { page: 'audit', label: 'Activity log', icon: 'activity' },
  { page: 'settings', label: 'Settings', icon: 'settings' },
]
function route() {
  const [path, search] = location.hash.replace(/^#\/?/, '').split('?')
  const [raw, id] = path.split('/')
  return { page: (nav.some(item => item.page === raw) ? raw : 'overview') as Page, id, params: new URLSearchParams(search) }
}

const inviteToken = new URLSearchParams(location.hash.slice(1)).get('invite') ?? ''
if (inviteToken) history.replaceState(null, '', location.pathname + location.search)

function App() {
  const [invite, setInvite] = useState(inviteToken)
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const [bootError, setBootError] = useState('')
  const [revision, setRevision] = useState(0)
  const [current, setCurrent] = useState(route)
  const [mobileNav, setMobileNav] = useState(false)
  const [search, setSearch] = useState(false)
  const [newTicket, setNewTicket] = useState(false)
  const [notice, setNotice] = useState('')
  const [sessionError, setSessionError] = useState('')
  function announce(message: string) { setNotice(message) }
  useEffect(() => {
    const controller = new AbortController()
    api<User>('/auth/me', { signal: controller.signal }).then(setUser).catch(error => {
      if (!controller.signal.aborted && !(error instanceof ApiError && error.status === 401)) setBootError(errorMessage(error))
    }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [revision])
  useEffect(() => {
    const onHash = () => { setCurrent(route()); setMobileNav(false); window.scrollTo(0, 0) }
    const onKey = (event: KeyboardEvent) => {
      if (user && (event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        if (!document.querySelector('dialog[open]')) setSearch(true)
      }
      if (event.key === 'Escape') setMobileNav(false)
    }
    const expire = () => { setUser(null); setSearch(false); setNewTicket(false); setSessionError('Your session expired. Sign in again to continue.') }
    window.addEventListener('hashchange', onHash)
    window.addEventListener('keydown', onKey)
    window.addEventListener('resolve:expired', expire)
    return () => { window.removeEventListener('hashchange', onHash); window.removeEventListener('keydown', onKey); window.removeEventListener('resolve:expired', expire) }
  }, [user])
  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => setNotice(''), 3800)
    return () => window.clearTimeout(timer)
  }, [notice])
  async function signOut() {
    try {
      await api('/auth/logout', { method: 'POST' })
      setUser(null); setMobileNav(false); setNotice(''); location.hash = '#/overview'
    } catch (error) { announce(errorMessage(error)) }
  }
  if (loading) return <div className="boot"><Mark /><Loading label="Opening Resolve…" /></div>
  if (bootError) return <div className="boot"><Mark /><ErrorBanner message={bootError} retry={() => { setBootError(''); setLoading(true); setRevision(d => d + 1) }} /></div>
  if (!user) return <Auth invite={invite} initialError={sessionError} onAuth={next => { setInvite(''); setSessionError(''); setUser(next) }} />
  const p = current.page
  const canWrite = user.role !== 'viewer'
  return <div className="workspace">
    <a className="skip-link" href="#main-content" onClick={event => { event.preventDefault(); document.getElementById('main-content')?.focus() }}>Skip to content</a>
    {mobileNav && <button type="button" className="scrim" onClick={() => setMobileNav(false)} aria-label="Close navigation" />}
    <aside className={'sidebar' + (mobileNav ? ' shown' : '')} aria-label="Workspace sidebar">
      <a href="#/overview" className="brand"><Mark /><span>Resolve<small>SUPPORT OPS</small></span></a>
      <div className="org"><div className="org-avatar">{initials(user.organization)}</div><div><b title={user.organization}>{user.organization}</b><small>{user.is_demo ? 'Demo workspace' : 'Workspace'}</small></div></div>
      <nav aria-label="Workspace navigation">
        <span className="section-label">WORKSPACE</span>
        {nav.map(item => <a key={item.page} href={'#/' + item.page} aria-current={p === item.page ? 'page' : undefined}><Icon name={item.icon} /><span>{item.label}</span></a>)}
      </nav>
      <div className="sidebar-bottom">
        <div className="system-note"><Icon name="shield" size={15} /> {user.is_demo ? 'Private demo data' : 'Private workspace'}</div>
        <div className="account"><div className="avatar">{initials(user.name)}</div><div className="account-text"><b title={user.name}>{user.name}</b><small title={user.email}>{user.role}</small></div><button className="icon-button" onClick={() => void signOut()} aria-label="Sign out" title="Sign out"><Icon name="logout" size={17} /></button></div>
      </div>
    </aside>
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-left"><button className="icon-button mobile-menu" type="button" aria-label="Open navigation" aria-expanded={mobileNav} onClick={() => setMobileNav(v => !v)}><Icon name="menu" /></button><span className="top-workspace">{user.organization}</span><Icon name="chevron" size={12} /><b>{nav.find(item => item.page === p)?.label}</b></div>
        <div className="topbar-actions"><Alerts /><button className="button global-search" onClick={() => setSearch(true)}><Icon name="search" size={16} /><span>Search evidence</span><kbd>Ctrl K</kbd></button>{canWrite && <button className="button primary" onClick={() => setNewTicket(true)}><Icon name="plus" size={17} /><span>New ticket</span></button>}</div>
      </header>
      <main tabIndex={-1} id="main-content" className={'main ' + p}>
        {p === 'overview' && <Overview demo={user.is_demo} canWrite={canWrite} newTicket={() => setNewTicket(true)} />}
        {p === 'tickets' && <Tickets demo={user.is_demo} canWrite={canWrite} id={current.id} params={current.params} revision={revision} newTicket={() => setNewTicket(true)} announce={announce} />}
        {p === 'knowledge' && <Knowledge canWrite={canWrite} id={current.id} announce={announce} onSearch={() => setSearch(true)} />}
        {p === 'intelligence' && <Intelligence admin={['owner', 'admin'].includes(user.role)} />}
        {p === 'audit' && <Audit />}
        {p === 'settings' && <WorkspaceSettings user={user} onUser={setUser} announce={announce} />}
      </main>
    </div>
    {search && <Modal title="Search evidence" description="Look up past incidents, runbooks, and log excerpts in this workspace." wide onClose={() => setSearch(false)}><EvidenceSearch onNavigate={() => setSearch(false)} /></Modal>}
    {newTicket && <Modal title="New ticket" description="Record the symptoms and any error messages. Those details help Resolve find relevant evidence." onClose={() => setNewTicket(false)}>
      <TicketForm onCancel={() => setNewTicket(false)} onSave={ticket => { setNewTicket(false); announce('Ticket created.'); setRevision(v => v + 1); location.hash = ticketRoute(ticket) }} />
    </Modal>}
    <div className="toast-region" aria-live="polite">{notice && <div className="toast"><Icon name="activity" size={17} />{notice}<button className="icon-button" onClick={() => setNotice('')} aria-label="Dismiss notification"><Icon name="close" size={15} /></button></div>}</div>
  </div>
}

function Auth({ onAuth, initialError, invite }: { onAuth: (user: User) => void; initialError: string; invite: string }) {
  const [register, setRegister] = useState(Boolean(invite))
  const config = useResource<{ demo_enabled: boolean; signup_enabled: boolean }>('/config')
  const [error, setError] = useState(initialError)
  const [pending, setPending] = useState<'credentials' | 'demo' | null>(null)
  const [demoVisible, setDemoVisible] = useState(true)
  async function submit(mode: 'credentials' | 'demo', event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault(); setError(''); setPending(mode)
    const body = event ? Object.fromEntries(new FormData(event.currentTarget)) : undefined
    if (body && register && invite) body.invite_token = invite
    try {
      onAuth(await api<User>('/auth/' + (mode === 'demo' ? 'demo' : register ? 'register' : 'login'), { method: 'POST', body }))
    } catch (error) {
      if (mode === 'demo' && error instanceof ApiError && [403, 404].includes(error.status)) {
        setDemoVisible(false); setError('Demo access is disabled here. Sign in or create a workspace.')
      } else setError(errorMessage(error))
    } finally { setPending(null) }
  }
  return <main className="auth">
    <section className="auth-story">
      <div className="brand"><Mark /><span>Resolve<small>SUPPORT OPS</small></span></div>
      <div className="auth-copy">
        <span className="eyebrow">TECHNICAL SUPPORT</span>
        <h1>From ticket<br />to <em>evidence.</em></h1>
        <p>Find matching incidents and runbooks, check the source, and record what worked.</p>
      </div>
      <Signal />
    </section>
    <section className="auth-content">
      <div className="auth-panel">
        <div className="brand auth-mobile-brand"><Mark /><span>Resolve<small>SUPPORT OPS</small></span></div>
        <p className="eyebrow">{register ? 'JOIN RESOLVE' : 'WORKSPACE ACCESS'}</p>
        <h2>{register ? invite ? 'Accept invitation' : 'Create a workspace' : 'Sign in to Resolve'}</h2>
        <p className="muted">{register ? invite ? 'Use the email address your workspace invited.' : 'Start with your own private ticket queue and knowledge base.' : 'Continue to your technical support workspace.'}</p>
        <ErrorBanner message={error} />
        <ErrorBanner message={config.error} retry={config.reload} />
        <form className="form-stack" onSubmit={event => void submit('credentials', event)}>
          {register && <div className="form-grid"><Field label="Your name"><input name="name" required maxLength={120} autoComplete="name" placeholder="Sam Taylor" /></Field>{!invite && <Field label="Workspace name"><input name="organization" required maxLength={120} autoComplete="organization" placeholder="Support team" /></Field>}</div>}
          <Field label="Email"><input name="email" required type="email" maxLength={254} autoComplete="email" placeholder="you@example.com" /></Field>
          <Field label="Password" note={register ? 'Use at least 10 characters.' : undefined}><input name="password" type="password" required minLength={register ? 10 : undefined} maxLength={128} autoComplete={register ? 'new-password' : 'current-password'} placeholder="Enter your password" /></Field>
          <button type="submit" className="button primary auth-submit" disabled={Boolean(pending)}>{pending === 'credentials' ? 'One moment…' : register ? invite ? 'Join workspace' : 'Create workspace' : 'Sign in'}<Icon name="arrow" size={16} /></button>
        </form>
        {(config.data?.signup_enabled || invite) && <p className="switch-auth">{register ? 'Already have a workspace?' : 'New to Resolve?'} <button className="text-button" type="button" onClick={() => { setRegister(v => !v); setError('') }} disabled={Boolean(pending)}>{register ? 'Sign in' : invite ? 'Accept invitation' : 'Create a workspace'}</button></p>}
        {demoVisible && config.data?.demo_enabled && !invite && <><div className="divider-text">OR EXPLORE FIRST</div><button type="button" className="button secondary demo-button" disabled={Boolean(pending)} onClick={() => void submit('demo')}>{pending === 'demo' ? 'Preparing demo…' : 'Open sample workspace'}<Icon name="arrow" size={16} /></button><small className="demo-help">Start with synthetic data. No account or API key needed.</small></>}
      </div>
    </section>
  </main>
}
createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)

function Alerts() {
  const [open,show]=useState(false)
  const {data,error,reload}=useResource<{id:string;title:string;critical:boolean;overdue:boolean;rule_alert:boolean}[]>('/notifications')
  useEffect(()=>{
    const refresh=()=>{if(!document.hidden) reload()}
    const timer=setInterval(refresh,30000)
    window.addEventListener('focus',refresh)
    return ()=>{clearInterval(timer);window.removeEventListener('focus',refresh)}
  },[reload])
  return <><button className="button alerts" aria-label="Active alerts" onClick={()=>{reload();show(true)}}>
    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M5 10a7 7 0 0 1 14 0v4l2 4H3l2-4zM10 21h4"/></svg>
    {(error || !!data?.length) && <b>{error?'!':data?.length===100?'99+':data?.length}</b>}</button>
    {open && <Modal title="Active alerts" description="Critical, overdue and rule-flagged tickets. Refreshes every 30 seconds while visible. Showing up to 100." onClose={()=>show(false)}>
      <ErrorBanner message={error} retry={reload}/>
      {data?.length===0 && <p>No active alerts.</p>}
      {data?.map(a=><a key={a.id} className="insight-row" href={'#/tickets/'+a.id} onClick={()=>show(false)}><span>{a.title}<small>{[a.critical && 'Critical',a.overdue && 'Overdue',a.rule_alert && 'Routing rule'].filter(Boolean).join(' / ')}</small></span></a>)}
    </Modal>}</>
}
