import { useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import { api, errorMessage, useResource } from './api'
import { ErrorBanner, Field, Icon, Loading, Modal, PageHead } from './ui'
import { shortDate } from './types'
import './intelligence.css'

type Incident = { id: string; title: string; status: string; created_at: string; codes: string[] }
type Workflow = { phrase: string; also: string; severity: string; assign_to: string; escalate: boolean; notify: boolean }
type Day = {date:string; opened:number; resolved:number; attempts:number; worked:number}
type Policy = { workflows: Workflow[]; dependencies: [string,string][]; match: string; assign_to: string; escalate: boolean; hourly_cost: number; currency: string; baseline_minutes: number; sla_hours: number }
type Report = {
  trends: Day[]
  policy: Policy
  metrics: { total: number; resolved: number; mttr: number | null; within_sla: number; repeats: number; attempts: number; worked: number; minutes: number; cost: number | null; saved: number | null; first_contact: number; attempted_tickets: number; cited: number }
  groups: { key: string; week: number; previous: number; forecast: number; repeat_chance: number; change_mentions: number; surge: boolean; tickets: Incident[] }[]
  sources: { id: string; title: string; reasons: string[]; wins: number; losses: number }[]
  components: { name: string; tickets: Incident[] }[]
  links: { id: string; source_id: string; title: string }[]
  teams: Record<string, { tickets: number; resolved: number; minutes: number }>
  environments: Record<string, { attempts: number; wins: number }>
  gaps: Incident[]; overdue: Incident[]
}
function percent(n: number, total: number) { return total ? Math.round(n / total * 100) + '%' : '—' }
function Rows({ tickets }: { tickets: Incident[] }) {
  return <>{tickets.map(t => <a className="insight-row" key={t.id} href={'#/tickets/' + t.id}><span>{t.title}<small>{t.status.replace('_',' ')} {t.created_at && shortDate(t.created_at)}</small></span><Icon name="arrow" size={16} /></a>)}</>
}
function Patterns({ data }: { data: Report }) {
  return <div className="insight-grid"><section className="surface">
    <h2>Recurring incidents</h2><p>Grouped by diagnostic code or normalized title. A surge means at least three tickets in seven days and more than double the previous four-week average.</p>
    {!data.groups.length && <p>No repeating signatures yet.</p>}
    {data.groups.map(g => <details key={g.key} className="pattern">
      <summary>{g.key} &middot; {g.tickets.length} tickets {g.surge && <strong className="pill severity high">Surge</strong>}</summary>
      <div className="metric-band"><span><b>{g.week}</b>Last 7 days</span><span><b>{g.previous}</b>Prior weekly mean</span><span><b>{g.forecast}</b>Next 7 days, estimated</span></div>
      <p>Estimated chance of another report in the next seven days is {g.repeat_chance}% under a steady-rate model. This estimate has not been calibrated.</p>
      <p>{g.change_mentions} mention a deployment or change. Check the timeline for evidence before assigning a cause.</p>
      <Rows tickets={g.tickets} />
    </details>)}
    <p>Forecasts use 35 days of counts plus one assumed event over an extra week. Sparse history makes estimates uncertain.</p>
  </section><section className="surface"><h2>Past target &middot; {data.overdue.length}</h2><p>Active tickets older than the {data.policy.sla_hours}-hour resolution target.</p><Rows tickets={data.overdue} />
    <h2>Knowledge gaps &middot; {data.gaps.length}</h2><p>Insufficient evidence with no published fix yet.</p><Rows tickets={data.gaps} /></section></div>
}
function Graph({ data }: { data: Report }) {
  const [selected, setSelected] = useState('')
  const [node, setNode] = useState('')
  const graph = useRef<HTMLDivElement>(null)
  const [edges, setEdges] = useState<string[]>([])
  useLayoutEffect(() => {
    const root = graph.current
    if (!root) return
    function draw() {
      if (!root) return
      const box = root.getBoundingClientRect()
      const lines: string[] = []
      const groups = root.querySelectorAll<HTMLElement>('.graph-column')
      for (const i of [0, 1]) {
        const start = groups[i].querySelector('[aria-pressed=true]')?.getBoundingClientRect()
        if (!start || start.top < groups[i].getBoundingClientRect().top || start.bottom > groups[i].getBoundingClientRect().bottom) continue
        const target = groups[i+1].getBoundingClientRect()
        for (const el of groups[i+1].querySelectorAll('button, a')) {
          const end = el.getBoundingClientRect()
          if (end.top < target.top || end.bottom > target.bottom) continue
          const x = start.right - box.left, y = start.top + start.height / 2 - box.top
          const u = end.left - box.left, v = end.top + end.height / 2 - box.top
          const m = (x + u) / 2
          lines.push('M' + x + ' ' + y + ' C' + m + ' ' + y + ' ' + m + ' ' + v + ' ' + u + ' ' + v)
        }
      }
      setEdges(lines)
    }
    const observer = new ResizeObserver(draw)
    observer.observe(root)
    root.addEventListener('scroll', draw, true)
    draw()
    return () => { observer.disconnect(); root.removeEventListener('scroll', draw, true) }
  }, [data, selected, node])
  const component = data.components.find(c => c.name === selected) ?? data.components[0]
  if (!component) return <section className="surface"><h2>No components detected</h2><p>Include a service name such as service=checkout in a ticket description.</p></section>
  const ticket = component.tickets.find(t => t.id === node) ?? component.tickets[0]
  const links = data.links.filter(l => l.id === ticket.id)
  return <section className="surface"><h2>Knowledge graph</h2><p>Explore mentions and citations. Select a component and an incident to trace its sources. A mention alone does not establish a dependency.</p>
    <div className="graph" ref={graph}>
      <svg aria-hidden="true">{edges.map((edge, i) => <path d={edge} key={i} />)}</svg>
      <div className="graph-column"><h3>Component</h3>{data.components.map(c => <button key={c.name} aria-pressed={component === c} onClick={() => { setSelected(c.name); setNode('') }}>{c.name} ({c.tickets.length})</button>)}</div>
      <div className="graph-column"><h3>Related incidents</h3>{component.tickets.map(t => <button key={t.id} aria-pressed={t === ticket} onClick={() => setNode(t.id)}>{t.title}</button>)}</div>
      <div className="graph-column"><h3>Evidence</h3><a href={'#/tickets/' + ticket.id}>Open ticket &rarr;</a><p>{ticket.codes.join(' / ')}</p>
        {links.length ? links.map(l => <a key={l.source_id} href={'#/knowledge/' + l.source_id}>{l.title} &rarr;</a>) : <p>No cited source. Open the ticket to investigate.</p>}</div>
    </div>
  </section>
}
function Dependencies({data}: {data:Report}) {
  const links = data.policy.dependencies
  const names = Array.from(new Set(links.flat())).sort()
  const [root,select] = useState('')
  const service = names.includes(root) ? root : names[0]
  function paths(reverse:boolean) {
    const seen = new Set([service])
    const queue = [[service]]
    for (const path of queue) {
      for (const pair of links) {
        const [from,to] = reverse ? [pair[1],pair[0]] : pair
        if (from === path[path.length-1] && !seen.has(to)) {
          seen.add(to)
          queue.push([...path,to])
        }
      }
    }
    return queue.slice(1)
  }
  return <section className="surface trace"><h2>Service dependencies</h2>
    <p>Each arrow points to a required service. Edit connections in Rules. Open tickets are matched by component name and do not establish causality.</p>
    {service && <><Field label="Investigate service"><select value={service} onChange={e=>select(e.target.value)}>{names.map(n=><option key={n}>{n}</option>)}</select></Field>
    {[true,false].map(reverse=><div key={String(reverse)}><h3>{reverse?'Potentially affected services':'Required services'}</h3>
      {!paths(reverse).length && <p>No connections recorded in this direction.</p>}
      {paths(reverse).map(path=>{
        const name=path[path.length-1]
        const active=data.components.find(c=>c.name.toLowerCase()===name)?.tickets.filter(t=>['open','in_progress'].includes(t.status)) || []
        return <details key={name}><summary>{(reverse?[...path].reverse():path).join(' \u2192 ')} ({active.length} active)</summary><Rows tickets={active}/>{!active.length && <p>No matching active tickets.</p>}</details>
      })}</div>)}</>}
  </section>
}

function Trends({days}:{days:Day[]}) {
  const [range,setRange]=useState(7)
  const [index,inspect]=useState(6)
  const rows=days.slice(-range)
  const day=rows[index]
  const peak=Math.max(1,...rows.flatMap(d=>[d.opened,d.resolved]))
  const csv=['date_utc,opened,resolved,attempts,worked',...rows.map(d=>[d.date,d.opened,d.resolved,d.attempts,d.worked].join(','))].join('\r\n')
  return <section className="surface trend"><h2>Ticket activity</h2>
    <div className="trend-tools"><select aria-label="Reporting period" value={range} onChange={e=>{setRange(+e.target.value); inspect(+e.target.value-1)}}>
      {[7,28,84].map(n=><option key={n} value={n}>Last {n} days</option>)}</select>
    <a className="button" download={'resolve-'+range+'-days.csv'} href={'data:text/csv;charset=utf-8,'+encodeURIComponent(csv)}>Download CSV</a></div>
    <p>Daily volume (UTC) &middot; Scale 0 to {peak}</p>
    <div className="bars">{rows.map((d,i)=><button key={d.date} aria-pressed={index===i} aria-label={d.date+' opened '+d.opened+' resolved '+d.resolved} onFocus={()=>inspect(i)} onMouseEnter={()=>inspect(i)} onClick={()=>inspect(i)}>
      <i style={{height:100*d.opened/peak+'%'}}/><i style={{height:100*d.resolved/peak+'%'}}/></button>)}</div>
    <div className="dates"><span>{rows[0].date}</span>{rows[range-1].date}</div>
    <p><strong>{day.date}</strong> &middot; <b>{day.opened} opened</b> &middot; <b>{day.resolved} resolved</b> &middot; {day.worked} of {day.attempts} attempts worked</p>
  </section>
}

function Impact({ data }: { data: Report }) {
  const m = data.metrics
  const figures = [
    ['Mean time to resolution', m.mttr === null ? '—' : m.mttr + ' min', m.resolved + ' timed resolutions'],
    ['Within target', percent(m.within_sla, m.resolved), data.policy.sla_hours + ' hours from creation'],
    ['Repeat incidents', percent(m.repeats, m.total), m.repeats + ' after the first occurrence'],
    ['Knowledge reuse', percent(m.cited, m.total), m.cited + ' tickets with current citations'],
    ['Successful fixes', percent(m.worked, m.attempts), m.worked + ' of ' + m.attempts + ' outcomes'],
    ['First contact', percent(m.first_contact, m.attempted_tickets), m.attempted_tickets + ' tickets with recorded outcomes'],
    ['Recorded effort', m.minutes + ' min', m.cost === null ? 'Set hourly cost to estimate spend' : data.policy.currency + ' ' + m.cost + ' estimated spend'],
    ['Estimated hours saved', m.saved === null ? '—' : (m.saved / 60).toFixed(2), data.policy.baseline_minutes ? 'Compared with ' + data.policy.baseline_minutes + ' min per successful ticket' : 'Set baseline minutes in Rules'],
  ]
  return <><Trends days={data.trends}/><div className="figures">{figures.map(([label,value,note]) => <div className="surface" key={label}>{label}<strong>{value}</strong><small>{note}</small></div>)}</div>
    <div className="insight-grid"><section className="surface"><h2>By current assignee</h2>{Object.entries(data.teams).map(([name,t]) => <div key={name} className="insight-row"><span>{name}<small>{t.minutes} recorded minutes</small></span><b>{t.resolved} / {t.tickets} resolved</b></div>)}</section>
    <section className="surface"><h2>Fix outcomes by environment</h2>{Object.entries(data.environments).map(([name,e]) => <div className="insight-row" key={name}><span>{name}</span><b>{e.wins} / {e.attempts} worked</b></div>)}<p>Record outcomes after trying a cited fix. Estimates reflect reported effort only. A dash indicates missing data.</p></section></div></>
}
function RuleEditor({ policy, close, saved }: { policy: Policy; close: () => void; saved: () => void }) {
  const blank = {phrase:'',also:'',severity:'',assign_to:'',escalate:false,notify:false}
  const [rules,update]=useState<Workflow[]>(policy.workflows.length ? policy.workflows : policy.match ? [{...blank,phrase:policy.match,assign_to:policy.assign_to,escalate:policy.escalate}] : [])
  const [edges,edit]=useState(policy.dependencies.map(pair=>pair.join(' -> ')).join('\n'))
  function change(i:number,patch:Partial<Workflow>) {update(rules.map((r,j)=>j===i?{...r,...patch}:r))}
  const [error,setError] = useState('')
  const [busy,setBusy] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = Object.fromEntries(new FormData(event.currentTarget))
    setBusy(true)
    try { await api('/workspace/rules', { method: 'PUT', body: { ...fields, workflows:rules, dependencies:edges.toLowerCase().split('\n').filter(line=>line.trim()).map(line=>line.split('->').map(n=>n.trim())) } }); saved() }
    catch(err) { setError(errorMessage(err)) } finally { setBusy(false) }
  }
  return <Modal title="Workspace rules" description="Apply these targets to reports. Routing applies only to new tickets." onClose={close}>
    <form className="form-stack" onSubmit={event => void submit(event)}>
      <div className="form-grid">
        <Field label="Target hours"><input type="number" name="sla_hours" min={1} max={8760} required defaultValue={policy.sla_hours} /></Field>
        <Field label="Baseline minutes per fix"><input type="number" name="baseline_minutes" min={0} max={10080} required defaultValue={policy.baseline_minutes} /></Field>
        <Field label="Hourly cost"><input type="number" name="hourly_cost" min={0} max={1000000} required defaultValue={policy.hourly_cost} /></Field>
        <Field label="Currency"><select name="currency" defaultValue={policy.currency}>{['INR','USD','EUR','GBP'].map(c => <option key={c}>{c}</option>)}</select></Field>
      </div>
      <Field label="Service dependencies" note="One per line. Use lowercase names, for example checkout -> redis."><textarea rows={3} value={edges} onChange={e=>edit(e.target.value)}/></Field>
      <h3>Routing rules</h3><small>The first rule matching all conditions wins. Choose at least one action.</small>
      {rules.map((r,i)=><fieldset className="routing" key={i}><legend>Rule {i+1}</legend>
        <Field label="Contains"><input required maxLength={80} value={r.phrase} onChange={e=>change(i,{phrase:e.target.value})}/></Field>
        <Field label="Also contains (optional)"><input maxLength={80} value={r.also} onChange={e=>change(i,{also:e.target.value})}/></Field>
        <Field label="Severity"><select value={r.severity} onChange={e=>change(i,{severity:e.target.value})}><option value="">Any</option>{['low','medium','high','critical'].map(v=><option key={v}>{v}</option>)}</select></Field>
        <Field label="Assign unowned tickets to"><input maxLength={120} value={r.assign_to} onChange={e=>change(i,{assign_to:e.target.value})}/></Field>
        <label className="confirm-fix"><input type="checkbox" checked={r.escalate} onChange={e=>change(i,{escalate:e.target.checked})}/>Raise to critical</label>
        <label className="confirm-fix"><input type="checkbox" checked={r.notify} onChange={e=>change(i,{notify:e.target.checked})}/>Notify workspace</label>
        <button type="button" className="text-button" onClick={()=>update(rules.filter((_,j)=>j!==i))}>Remove rule</button>
      </fieldset>)}
      <button className="button" type="button" disabled={rules.length>=10} onClick={()=>update([...rules,blank])}>Add rule</button>
      <ErrorBanner message={error} /><button className="button primary" disabled={busy}>Save rules</button>
    </form>
  </Modal>
}
export function Intelligence({ admin }: { admin: boolean }) {
  const report = useResource<Report>('/intelligence')
  const [tab,setTab] = useState('Patterns')
  const [editing,setEditing] = useState(false)
  const data = report.data
  return <div className="page-wrap"><PageHead label="WORKSPACE / INSIGHTS" title="Intelligence" description="Trace repeat incidents and see which fixes worked across this workspace." action={<div className="header-actions"><button className="button secondary" onClick={report.reload}>Refresh</button>{admin && <button className="button primary" onClick={() => setEditing(true)}>Rules</button>}</div>} />
    <ErrorBanner message={report.error} retry={report.reload} />{report.pending && <Loading label="Comparing incidents" />}
    {data && <><div className="insight-tabs">{['Patterns','Knowledge graph','Dependencies','Source health','Impact'].map(name => <button aria-pressed={tab === name} key={name} onClick={() => setTab(name)}>{name}</button>)}</div>
      {tab === 'Patterns' && <Patterns data={data} />}
      {tab === 'Knowledge graph' && <Graph data={data} />}
      {tab === 'Dependencies' && <Dependencies data={data}/>}
      {tab === 'Source health' && <section className="surface"><h2>Source health</h2><p>Review possible conflicts, duplication and age. Outcomes show confirmed attempts only.</p>
        {!data.sources.length && <a className="text-button" href="#/knowledge">Add your first source</a>}
        {data.sources.map(d => <a className="insight-row" key={d.id} href={'#/knowledge/' + d.id}><span>{d.title}<small>{d.reasons.join(' / ') || 'No flags'}</small></span><b>{d.wins + d.losses ? d.wins + ' / ' + (d.wins + d.losses) + ' worked' : 'No attempts'}</b></a>)}</section>}
      {tab === 'Impact' && <Impact data={data} />}
      {editing && <RuleEditor policy={data.policy} close={() => setEditing(false)} saved={() => { setEditing(false); report.reload() }} />}
    </>}
  </div>
}
