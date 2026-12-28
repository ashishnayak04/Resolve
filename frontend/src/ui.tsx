import { useEffect, useRef, type ReactNode } from 'react'
import { severityNames, statusNames, type Severity, type Status } from './types'

const paths = {
  settings: 'M6 6h12M6 12h12M6 18h12M10 4v4m5 2v4m-5 2v4',
  overview: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z',
  tickets: 'M4 4h16v16H4zM4 9h16M8 13h5M8 16h8',
  book: 'M12 6c-2-2-5-2-8-2v15c3 0 6 0 8 2m0-15c2-2 5-2 8-2v15c-3 0-6 0-8 2m0-15v15',
  activity: 'M3 12h4l3-7 4 14 3-7h4',
  search: 'M19 19l-4-4m2-4a6 6 0 1 1-12 0 6 6 0 0 1 12 0Z',
  plus: 'M12 5v14M5 12h14',
  arrow: 'M5 12h14m-6-6 6 6-6 6',
  chevron: 'm9 6 6 6-6 6',
  back: 'M19 12H5m6 6-6-6 6-6',
  close: 'm6 6 12 12M18 6 6 18',
  menu: 'M4 6h16M4 12h16M4 18h16',
  logout: 'M10 5H5v14h5m3-13 6 6-6 6m-5-6h11',
  check: 'm5 12 4 4L19 6',
  layers: 'm12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5',
  target: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-5a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z',
  brief: 'M4 7h16v13H4zM9 7V4h6v3M4 12h16m-10 0v2h4v-2',
  file: 'M6 3h8l4 4v14H6zM14 3v5h4M9 12h6M9 16h6',
  upload: 'M12 16V4m-5 5 5-5 5 5M5 16v4h14v-4',
  edit: 'm4 16 12-12 4 4L8 20H4v-4Zm10-10 4 4',
  warn: 'M12 8v5m0 3h.01M4 19h16L12 4z',
  trash: 'M4 7h16M9 7V4h6v3m3 0-1 13H7L6 7m4 4v5m4-5v5',
  clock: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0-14v5l3 2',
  external: 'M13 5h6v6M19 5l-9 9m6-2v7H5V8h7',
  shield: 'm12 3 7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z',
  thumbs: 'M8 10v10H4V10h4Zm0 0 5-7 2 1-1 5h5l1 2-2 9H8',
  refresh: 'M20 9a8 8 0 1 0 0 6m0-11v5h-5',
  filter: 'M4 7h16M7 12h10m-7 5h4',
  help: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm-2-12a2 2 0 1 1 3 2c-1 .6-1 1-1 2m0 3h.01',
} as const
export type IconName = keyof typeof paths
export function Icon({ name, size = 18, className }: { name: IconName; size?: number; className?: string }) {
  return <svg aria-hidden="true" className={className} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]} /></svg>
}
export function Mark({ small = false }: { small?: boolean }) { return <img className={small ? 'mark small' : 'mark'} width={small ? 30 : 37} height={small ? 30 : 37} src="/resolve.svg" alt="" /> }
export function SeverityBadge({ value }: { value: Severity }) { return <span className={'pill severity ' + value}><span className="dot" />{severityNames[value] ?? value}</span> }
export function StatusBadge({ value }: { value: Status }) { return <span className={'pill status ' + value}><span className="dot" />{statusNames[value] ?? value}</span> }
export function ErrorBanner({ message, retry }: { message?: string; retry?: () => void }) {
  return message ? <div className="error-banner" role="alert"><Icon name="warn" /><span>{message}</span>{retry && <button className="button ghost compact" onClick={retry}>Retry</button>}</div> : null
}
export function Empty({ title, text, icon = 'tickets', action }: { title: string; text: string; icon?: IconName; action?: ReactNode }) {
  return <div className="empty"><div className="empty-icon"><Icon name={icon} size={22} /></div><strong>{title}</strong><p>{text}</p>{action}</div>
}
export function Loading({ label = 'Loading…' }: { label?: string }) {
  return <div className="loading" role="status"><span className="spinner" />{label}</div>
}
export function Modal({ title, description, children, onClose, wide }: { title: string; description?: string; children: ReactNode; onClose: () => void; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    dialog.showModal()
    return () => { if (dialog.open) dialog.close() }
  }, [])
  return <dialog ref={ref} className={wide ? 'modal wide' : 'modal'} aria-labelledby="modal-title" onCancel={event => { event.preventDefault(); onClose() }} onClick={event => { if (event.target === event.currentTarget) onClose() }}>
    <div className="modal-inner">
      <header className="modal-head"><div><h2 id="modal-title">{title}</h2>{description && <p>{description}</p>}</div><button type="button" className="icon-button" onClick={onClose} aria-label="Close dialog"><Icon name="close" /></button></header>
      {children}
    </div>
  </dialog>
}
export function Field({ label, note, children }: { label: string; note?: string; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}{note && <small>{note}</small>}</label>
}

export function Signal() {
  return <svg className="wave-art" viewBox="0 0 600 300" fill="none" aria-hidden="true" preserveAspectRatio="none">
    {Array.from({ length: 38 }, (_, i) => (
      <path key={i} stroke={i % 6 ? 'currentColor' : '#bcffcc'} strokeWidth={i % 6 ? 1 : 1.6}
        d={`M-10 ${210 + i * 3} C140 ${220 - i * 6} 180 ${345 - i * 5} 302 ${156 + i * 2} S465 ${12 + i * 8} 622 ${76 - i * 3}`} />
    ))}
  </svg>
}

export function PageHead({ label, title, description, action }: { label: string; title: string; description: string; action?: React.ReactNode }) {
  return <header className="page-head"><div><p className="eyebrow">{label}</p><h1>{title}</h1><p className="page-description">{description}</p></div>{action}</header>
}
