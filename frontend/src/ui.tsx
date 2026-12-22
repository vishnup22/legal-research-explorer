import type { ReactNode } from 'react'
import { paragraphLabel, shortName, words } from './text'

export function ErrorNote({ message }: { message: string }) {
  return message ? <p className="error-note" role="alert">{message}</p> : null
}

export function Pill({ tone = 'plain', children }: { tone?: string; children: ReactNode }) {
  return <span className={`pill ${tone}`}>{children}</span>
}

export function Intro({ title, children }: { title: string; children: ReactNode }) {
  return (
    <header className="intro">
      <h1>{title}</h1>
      <p>{children}</p>
    </header>
  )
}

export function Tabs<T extends string>({ label, options, value, onChange }: {
  label: string
  options: ReadonlyArray<readonly [T, string]>
  value: T
  onChange: (value: T) => void
}) {
  return (
    <div className="tabs" role="group" aria-label={label}>
      {options.map(([id, text]) => (
        <button key={id} aria-pressed={value === id} onClick={() => onChange(id)}>{text}</button>
      ))}
    </div>
  )
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

/** Shows stage inputs and outputs as labeled text instead of raw JSON. */
export function Readable({ value }: { value: unknown }) {
  if (value === null || value === undefined || value === '') return <span className="muted">none</span>
  if (typeof value === 'boolean') return <>{value ? 'yes' : 'no'}</>
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="muted">none</span>
    if (value.every((item) => !isRecord(item))) return <>{value.map(String).join(typeof value[0] === 'string' ? '; ' : ', ')}</>
    return (
      <ol className="readable-list">
        {value.map((item, index) => <li key={index}><ReadableItem item={item} /></li>)}
      </ol>
    )
  }
  if (isRecord(value)) {
    if (Object.values(value).every((item) => item === null)) return <span className="muted">none</span>
    return (
      <dl className="readable">
        {Object.entries(value).map(([key, item]) => (
          <div key={key}>
            <dt>{words(key)}</dt>
            <dd><Readable value={item} /></dd>
          </div>
        ))}
      </dl>
    )
  }
  return <>{String(value)}</>
}

function ReadableItem({ item }: { item: unknown }) {
  if (!isRecord(item)) return <>{String(item)}</>
  if (typeof item.passage === 'string') {
    return (
      <>
        <strong>{shortName(String(item.citation))}, {paragraphLabel(String(item.chunk_id))}</strong>
        <p>{item.passage}</p>
        {item.graph_reason ? <p className="muted">{String(item.graph_reason)}</p> : null}
      </>
    )
  }
  if (Array.isArray(item.hits)) {
    return (
      <>
        <strong>{String(item.label)}</strong>
        <p>{item.hits.map((hit) => `${shortName(String(hit.citation))} ${paragraphLabel(String(hit.chunk_id))}`).join('; ')}</p>
      </>
    )
  }
  if (typeof item.statement === 'string') {
    const note = item.invalidation_reason ?? (item.approval ? `Review status: ${String(item.approval)}` : null)
    return (
      <>
        {item.label ? <strong>{String(item.label)}</strong> : null}
        <p>{item.statement}</p>
        {note ? <p className="muted">{String(note)}</p> : null}
      </>
    )
  }
  return <Readable value={item} />
}
