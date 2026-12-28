import { useState, type FormEvent } from 'react'
import { Imports } from './imports'
import { api, errorMessage, useResource } from './api'
import { ErrorBanner, Field, Icon, Loading, Modal } from './ui'
import { fullDate, initials, type Id, type User } from './types'

type Member = { id: Id; name: string; email: string; role: string; created_at: string }
type Intake = { enabled: boolean; url: string; created_at: string | null; last_used_at: string | null }
type Invite = { invite_url: string; email: string; role: string; expires_in: number }
type Props = { user: User; onUser: (user: User) => void; announce: (message: string) => void }
const roles: Record<string, string> = { owner: 'Owner', admin: 'Administrator', agent: 'Agent', viewer: 'Viewer' }
function Reveal({ value, label, announce }: { value: string; label: string; announce: Props['announce'] }) {
  const [error, setError] = useState('')
  async function copy() {
    setError('')
    try { await navigator.clipboard.writeText(value); announce(label + ' copied.') }
    catch { setError('Clipboard access is unavailable. Select and copy the value manually.') }
  }
  return <div className="reveal"><div className="reveal-input"><input aria-label={label} readOnly value={value} onFocus={event => event.currentTarget.select()} /><button className="button secondary" type="button" onClick={() => void copy()}>Copy</button></div><ErrorBanner message={error} /></div>
}
export function WorkspaceSettings({ user, onUser, announce }: Props) {
  const admin = user.role === 'owner' || user.role === 'admin'
  const intakeOwner = user.role === 'owner' && !user.is_demo
  const members = useResource<Member[]>(admin ? '/workspace/members' : null)
  const intake = useResource<Intake>(intakeOwner ? '/workspace/intake' : null)
  const [updating, setUpdating] = useState(false)
  const [updateError, setUpdateError] = useState('')
  const [inviting, setInviting] = useState(false)
  const [inviteError, setInviteError] = useState('')
  const [invitePending, setInvitePending] = useState(false)
  const [invitation, setInvitation] = useState<Invite | null>(null)
  const [intakeAction, setIntakeAction] = useState<'rotate' | 'revoke' | null>(null)
  const [intakeError, setIntakeError] = useState('')
  const [intakePending, setIntakePending] = useState(false)
  const [token, setToken] = useState('')
  async function rename(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setUpdateError(''); setUpdating(true)
    try {
      const name = String(new FormData(event.currentTarget).get('name') ?? '').trim()
      onUser(await api<User>('/workspace', { method: 'PATCH', body: { name } }))
      announce('Workspace name updated.')
    } catch (error) { setUpdateError(errorMessage(error)) } finally { setUpdating(false) }
  }
  async function invite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setInviteError(''); setInvitePending(true)
    try { setInvitation(await api<Invite>('/workspace/invitations', { method: 'POST', body: Object.fromEntries(new FormData(event.currentTarget)) })) }
    catch (error) { setInviteError(errorMessage(error)) } finally { setInvitePending(false) }
  }
  async function changeIntake() {
    if (!intakeAction) return
    setIntakePending(true); setIntakeError('')
    try {
      if (intakeAction === 'rotate') {
        const result = await api<Intake & { token: string }>('/workspace/intake', { method: 'POST' })
        setToken(result.token)
      } else {
        await api('/workspace/intake', { method: 'DELETE' })
        announce('Intake token revoked.')
      }
      intake.reload(); setIntakeAction(null)
    } catch (error) { setIntakeError(errorMessage(error)) } finally { setIntakePending(false) }
  }
  function closeInvite() { if (!invitePending) { setInviting(false); setInvitation(null); setInviteError('') } }
  return <div className="page-wrap settings-page">
    <header className="page-head"><div><p className="eyebrow">WORKSPACE / ADMINISTRATION</p><h1>Settings</h1><p className="page-description">Manage your profile, workspace access, and ticket intake.</p></div></header>
    <div className="settings-stack">
      <section className="surface"><div className="surface-head"><div><h2>Your account</h2><p>Signed-in identity and access level</p></div><Icon name="shield" size={19} /></div><div className="settings-body"><div className="settings-account"><span className="avatar">{initials(user.name)}</span><div><b>{user.name}</b><p className="muted">{user.email}</p></div><span className="pill">{roles[user.role] ?? user.role}</span></div>{user.role === 'viewer' && <p className="muted">You can review tickets and sources but cannot modify them.</p>}</div></section>
      {admin && <section className="surface"><div className="surface-head"><div><h2>Workspace members</h2><p>People with access to this workspace</p>{!user.is_demo && <small style={{overflowWrap:"anywhere"}}>Workspace ID {user.organization_id}</small>}</div>{!user.is_demo && <button type="button" className="button secondary compact" onClick={() => setInviting(true)}><Icon name="plus" size={15} /> Invite member</button>}</div><div className="settings-body"><form onSubmit={event => void rename(event)} className="form-stack"><ErrorBanner message={updateError} /><div className="settings-form-row"><Field label="Workspace name"><input name="name" required minLength={2} maxLength={120} defaultValue={user.organization} /></Field><button type="submit" className="button secondary" disabled={updating}>{updating ? 'Saving…' : 'Update name'}</button></div></form>
      <ErrorBanner message={members.error} retry={members.reload} />{members.pending && <Loading label="Loading members…" />}{members.data && <ul className="member-list">{members.data.map(member => <li key={member.id}><span className="avatar">{initials(member.name)}</span><div><b>{member.name}</b><p className="muted">{member.email}</p></div><span className="pill">{roles[member.role] ?? member.role}</span></li>)}</ul>}{user.is_demo && <p className="muted">Invitations are disabled in sample workspaces.</p>}</div></section>}
      {admin && <Imports />}
      {intakeOwner && <section className="surface"><div className="surface-head"><div><h2>Ticket intake API</h2><p>Receive tickets from a trusted service without a human session.</p></div><Icon name="external" size={18} /></div><div className="settings-body"><ErrorBanner message={intake.error} retry={intake.reload} />{intake.pending && <Loading label="Loading intake credentials…" />}{intake.data && <>
        <div className="settings-status"><span className={'pill status ' + (intake.data.enabled ? 'resolved' : 'closed')}><span className="dot" />{intake.data.enabled ? 'Enabled' : 'Disabled'}</span>{intake.data.last_used_at && <small>Last used {fullDate(intake.data.last_used_at)}</small>}</div>
        <p className="muted">Keep the bearer token in a server secret, never in frontend code or a repository. Reuse a source and external ID to safely retry the same ticket.</p>
        <p className="muted">For Grafana or Prometheus Alertmanager, send firing alerts with the same bearer token.</p>
        <pre className="integration-code">{intake.data.url.replace('/tickets', '/alerts/grafana')}{'\n'}{intake.data.url.replace('/tickets', '/alerts/prometheus')}</pre>
        <pre className="integration-code">curl -X POST '{intake.data.url}'{' \\\n'}  -H "Authorization: Bearer $RESOLVE_INTAKE_TOKEN"{' \\\n'}  -H 'Content-Type: application/json'{' \\\n'}  -d '{"{"}"title":"Checkout error","description":"Checkout reports HTTP 503","severity":"high","source":"support-desk","external_id":"incident-123"{"}"}'</pre>
        <div className="header-actions settings-actions"><button className="button primary" onClick={() => setIntakeAction('rotate')}>{intake.data.enabled ? 'Rotate token' : 'Generate token'}</button>{intake.data.enabled && <button className="button danger" onClick={() => setIntakeAction('revoke')}>Revoke token</button>}</div>
      </>}</div></section>}
    </div>
    {inviting && <Modal title={invitation ? 'Invitation ready' : 'Invite a member'} description={invitation ? 'Copy this private link and share it with the invited email address. It expires in 24 hours and can only be used once.' : 'Create a private sign-up link for this email address. Resolve does not send an email.'} onClose={closeInvite}>
      {invitation ? <><p className="invite-summary"><b>{invitation.email}</b> · {roles[invitation.role] ?? invitation.role}</p><Reveal value={invitation.invite_url} label="Invitation link" announce={announce} /><div className="modal-actions"><button className="button primary" onClick={closeInvite}>Done</button></div></> :
        <form className="form-stack" onSubmit={event => void invite(event)}><ErrorBanner message={inviteError} /><Field label="Email address"><input name="email" type="email" autoComplete="off" required maxLength={254} /></Field><Field label="Workspace role"><select name="role" defaultValue="agent"><option value="agent">Agent</option><option value="viewer">Viewer</option>{user.role === 'owner' && <option value="admin">Administrator</option>}</select></Field><div className="modal-actions"><button className="button secondary" type="button" onClick={closeInvite} disabled={invitePending}>Cancel</button><button className="button primary" type="submit" disabled={invitePending}>{invitePending ? 'Creating…' : 'Create invitation'}</button></div></form>}
    </Modal>}
    {intakeAction && <Modal title={intakeAction === 'revoke' ? 'Revoke intake token?' : intake.data?.enabled ? 'Rotate intake token?' : 'Generate an intake token?'} description={intakeAction === 'revoke' ? 'External services using it will no longer be able to submit tickets.' : intake.data?.enabled ? 'The previous token stops working immediately. Copy the new token into each trusted integration.' : 'Only share it with trusted backend services. The token will be shown once.'} onClose={() => { if (!intakePending) { setIntakeAction(null); setIntakeError('') } }}>
      <ErrorBanner message={intakeError} /><div className="modal-actions"><button className="button secondary" disabled={intakePending} onClick={() => { setIntakeAction(null); setIntakeError('') }}>Cancel</button><button className={'button ' + (intakeAction === 'revoke' ? 'danger filled' : 'primary')} disabled={intakePending} onClick={() => void changeIntake()}>{intakePending ? 'One moment…' : intakeAction === 'revoke' ? 'Revoke' : intake.data?.enabled ? 'Rotate token' : 'Generate token'}</button></div></Modal>}
    {token && <Modal title="Copy the new intake token" description="This token is shown only once. Store it as a secret before closing this dialog." onClose={() => setToken('')}><Reveal value={token} label="Intake token" announce={announce} /><div className="modal-actions"><button className="button primary" onClick={() => setToken('')}>Done</button></div></Modal>}
  </div>
}
