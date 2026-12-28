export type Id = string | number
export type Severity = 'low' | 'medium' | 'high' | 'critical'
export type Status = 'open' | 'in_progress' | 'resolved' | 'closed'
export type Kind = 'runbook' | 'log' | 'incident' | 'guide'
export type User = { id: Id; name: string; email: string; role: string; organization: string; organization_id: Id; is_demo: boolean }
export type Citation = { id: Id; title: string; source: string; excerpt: string; score: number }
export type Diagnosis = { answer: string; confidence: number; abstained: boolean; citations: Citation[]; steps: string[]; mode: string; stale?: boolean }
export type Note = { id: Id; text: string; author: string; created_at: string }
export type Ticket = { fix_id?: string | null; id: Id; title: string; description: string; severity: Severity; status: Status; assignee: string | null; created_at: string; updated_at: string; diagnosis: Diagnosis | null; notes: Note[]; feedback?: { rating: string; comment: string; created_at: string } | null }
export type Document = { origin_ticket?: string; verified_by?: string; id: Id; title: string; content: string; source: string; kind: Kind; created_at: string }
export type Dashboard = { surges: string[]; fixes: { published: number; cited_tickets: number }; next_ticket: Pick<Ticket, 'id' | 'title' | 'severity' | 'status' | 'assignee'> | null; total: number; open: number; in_progress: number; resolved: number; closed: number; documents: number; analyzed: number; recent_tickets: Ticket[]; by_severity: Partial<Record<Severity, number>> }
export type Event = { id: Id; actor: string; action: string; entity_type: string; entity_id: Id; detail: string | object | null; created_at: string }
export const severityNames: Record<Severity, string> = { critical: 'Critical', high: 'High', medium: 'Medium', low: 'Low' }
export const statusNames: Record<Status, string> = { open: 'Open', in_progress: 'In progress', resolved: 'Resolved', closed: 'Closed' }
export const kindNames: Record<Kind, string> = { runbook: 'Runbook', log: 'Log excerpt', incident: 'Past incident', guide: 'Guide' }
export function shortDate(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.valueOf()) ? value : new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' }).format(date)
}
export function fullDate(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.valueOf()) ? value : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date)
}
export function initials(value: string): string { return value.trim().split(/\s+/).slice(0, 2).map(name => name[0]).join('').toUpperCase() || 'R' }
export function ticketRoute(ticket: Pick<Ticket, 'id'>) { return '#/tickets/' + encodeURIComponent(ticket.id) }
