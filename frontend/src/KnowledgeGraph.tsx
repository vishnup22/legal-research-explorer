import { useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import type { GraphEdge, GraphNode } from './api'
import { arrange, decisionLinks, decisionsIn, viewDecision, type DecisionLink, type Related } from './graph'
import { docket, paragraphLabel, shortName } from './text'
import { Pill } from './ui'

type Line = { id: string; from: string; to: string; tone: string; arrow?: boolean; offset?: number }

/** Where a ray leaving (x, y) exits a rectangle. */
function exit(rect: DOMRect, x: number, y: number, dx: number, dy: number) {
  const tx = dx === 0 ? Infinity : ((dx > 0 ? rect.right : rect.left) - x) / dx
  const ty = dy === 0 ? Infinity : ((dy > 0 ? rect.bottom : rect.top) - y) / dy
  const t = Math.min(tx, ty)
  return { x: x + dx * t, y: y + dy * t }
}

function pathBetween(a: DOMRect, b: DOMRect, base: DOMRect, curved: boolean, offset: number): string {
  if (curved) {
    const right = b.left >= a.right
    const x1 = (right ? a.right : a.left) - base.left
    const x2 = (right ? b.left : b.right) - base.left
    const y1 = a.top + a.height / 2 - base.top
    const y2 = b.top + b.height / 2 - base.top
    const middle = (x1 + x2) / 2
    return `M${x1} ${y1} C${middle} ${y1} ${middle} ${y2} ${x2} ${y2}`
  }
  const ax = a.left + a.width / 2
  const ay = a.top + a.height / 2
  const dx = b.left + b.width / 2 - ax
  const dy = b.top + b.height / 2 - ay
  const length = Math.hypot(dx, dy) || 1
  const sx = (-dy / length) * offset
  const sy = (dx / length) * offset
  const start = exit(a, ax + sx, ay + sy, dx, dy)
  const end = exit(b, ax + dx + sx, ay + dy + sy, -dx, -dy)
  return `M${start.x - base.left} ${start.y - base.top} L${end.x - base.left} ${end.y - base.top}`
}

/** Draws lines between the boxes of its parent element, after the browser has laid them out. */
function Lines({ lines, curved = false, active }: {
  lines: Line[]
  curved?: boolean
  active?: string | null
}) {
  const svg = useRef<SVGSVGElement | null>(null)
  const [paths, setPaths] = useState<Record<string, string>>({})

  useLayoutEffect(() => {
    const element = svg.current?.parentElement
    if (!element) return
    const draw = () => {
      const base = element.getBoundingClientRect()
      const boxes = new Map(
        [...element.querySelectorAll<HTMLElement>('[data-node]')].map((box) => [box.dataset.node, box.getBoundingClientRect()]),
      )
      const next: Record<string, string> = {}
      for (const line of lines) {
        const a = boxes.get(line.from)
        const b = boxes.get(line.to)
        if (a && b) next[line.id] = pathBetween(a, b, base, curved, line.offset ?? 0)
      }
      setPaths(next)
    }
    const observer = new ResizeObserver(draw)
    observer.observe(element)
    return () => observer.disconnect()
  }, [lines, curved])

  return (
    <svg className="graph-lines" aria-hidden="true" ref={svg}>
      <defs>
        <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="context-stroke" />
        </marker>
      </defs>
      {lines.map((line) => {
        const state = !active ? '' : line.from === active || line.to === active ? 'on' : 'off'
        return paths[line.id] ? (
          <path key={line.id} data-from={line.from} data-to={line.to} className={`${line.tone} ${state}`} d={paths[line.id]} markerEnd={line.arrow ? 'url(#arrow)' : undefined} />
        ) : null
      })}
    </svg>
  )
}

function topic(node: GraphNode): string {
  const text = String(node.properties.title ?? '').split(' — ')[1] ?? ''
  return text.charAt(0).toUpperCase() + text.slice(1)
}

function DecisionBox({ node, onOpen, onHover }: {
  node: GraphNode
  onOpen: (id: string) => void
  onHover?: (id: string | null) => void
}) {
  return (
    <button
      className="node decision"
      data-node={node.id}
      onClick={() => onOpen(node.id)}
      onMouseEnter={() => onHover?.(node.id)}
      onMouseLeave={() => onHover?.(null)}
      onFocus={() => onHover?.(node.id)}
      onBlur={() => onHover?.(null)}
    >
      <strong>{shortName(node.label)}</strong>
      <span>{topic(node)}</span>
      <span className="node-meta">{docket(node.label)} · {String(node.properties.outcome)}</span>
    </button>
  )
}

function Overview({ decisions, links, onOpen }: {
  decisions: GraphNode[]
  links: DecisionLink[]
  onOpen: (id: string) => void
}) {
  const [active, setActive] = useState<string | null>(null)
  const { linked, alone, lines } = useMemo(() => {
    const touched = new Set(links.flatMap((link) => [link.from, link.to]))
    const byId = new Map(decisions.map((node) => [node.id, node]))
    const both = (link: DecisionLink) =>
      links.some((other) => other.kind !== link.kind && [other.from, other.to].sort().join() === [link.from, link.to].sort().join())
    return {
      linked: arrange(decisions.filter((node) => touched.has(node.id)).map((node) => node.id), links, 3).map((id) => byId.get(id)!),
      alone: decisions.filter((node) => !touched.has(node.id)),
      lines: links.map((link): Line => {
        // Two links between the same pair run side by side, whichever way each one points.
        const side = link.from < link.to ? 7 : -7
        return {
          ...link,
          tone: link.kind,
          arrow: link.kind === 'cites',
          offset: both(link) ? (link.kind === 'cites' ? side : -side) : 0,
        }
      }),
    }
  }, [decisions, links])
  const name = (id: string) => shortName(decisions.find((node) => node.id === id)?.label ?? id)

  return (
    <>
      <p className="legend">
        <span><i className="key cites" /> cites</span>
        <span><i className="key shares" /> addresses the same issue</span>
        <span className="muted">Point to a decision to trace its links. Select it to see the details.</span>
      </p>
      <div className="overview">
        <Lines lines={lines} active={active} />
        {linked.map((node) => <DecisionBox key={node.id} node={node} onOpen={onOpen} onHover={setActive} />)}
      </div>
      {alone.length ? (
        <div className="alone">
          <h3>No links to other decisions</h3>
          <div>{alone.map((node) => <DecisionBox key={node.id} node={node} onOpen={onOpen} />)}</div>
        </div>
      ) : null}
      <details>
        <summary>Read the {links.length} links as text</summary>
        <ul>
          {links.map((link) => (
            <li key={link.id}>
              {link.kind === 'cites'
                ? <><strong>{name(link.from)}</strong> cites <strong>{name(link.to)}</strong>. {link.detail}</>
                : <><strong>{name(link.from)}</strong> and <strong>{name(link.to)}</strong> both address {link.detail}.</>}
            </li>
          ))}
        </ul>
      </details>
    </>
  )
}

function Group({ title, tone, items, onOpen, empty }: {
  title: string
  tone: string
  items: Related[]
  onOpen: (id: string) => void
  empty?: string
}) {
  if (!items.length && !empty) return null
  return (
    <section className="node-group">
      <h3>{title}</h3>
      {items.length ? null : <p className="muted">{empty}</p>}
      {items.map(({ node, note, alsoIn }) => {
        const isDecision = node.kind === 'Decision'
        const isParty = node.kind === 'Party'
        return (
          <div className={`node ${tone}`} data-node={node.id} key={node.id}>
            {isParty ? <span className="node-meta">{note.toLowerCase()}</span> : null}
            {isDecision
              ? <button className="link" onClick={() => onOpen(node.id)}>{shortName(node.label)}</button>
              : <strong>{node.label}</strong>}
            {note && !isParty ? <span>{note}</span> : null}
            {alsoIn.length ? (
              <span className="node-meta">
                Also in{' '}
                {alsoIn.map((other, index): ReactNode => (
                  <span key={other.id}>
                    {index ? ', ' : ''}
                    <button className="link" onClick={() => onOpen(other.id)}>{shortName(other.label)}</button>
                  </span>
                ))}
              </span>
            ) : null}
          </div>
        )
      })}
    </section>
  )
}

function Focus({ node, nodes, edges, onOpen }: {
  node: GraphNode
  nodes: GraphNode[]
  edges: GraphEdge[]
  onOpen: (id: string) => void
}) {
  const view = useMemo(() => viewDecision(node.id, nodes, edges), [node.id, nodes, edges])
  const lines = useMemo(() => {
    const fan = (items: Related[], tone: string, direction?: 'in' | 'out'): Line[] =>
      items.map((item) => ({
        id: `${tone}-${direction ?? ''}-${item.node.id}`,
        from: direction === 'in' ? item.node.id : node.id,
        to: direction === 'in' ? node.id : item.node.id,
        tone,
        arrow: direction !== undefined,
      }))
    return [
      ...fan(view.parties, 'party'),
      ...fan(view.citedBy, 'cites', 'in'),
      ...fan(view.issues, 'issue'),
      ...fan(view.authorities, 'authority'),
      ...fan(view.cites, 'cites', 'out'),
    ]
  }, [node.id, view])

  return (
    <>
      <div className="focus">
        <Lines lines={lines} curved />
        <div className="focus-side">
          <Group title="Parties" tone="party" items={view.parties} onOpen={onOpen} />
          <Group title="Cited by" tone="cited" items={view.citedBy} onOpen={onOpen} empty="No other decision cites this one." />
        </div>
        <div className="node decision current" data-node={node.id}>
          <strong>{shortName(node.label)}</strong>
          <span>{topic(node)}</span>
          <span className="node-meta">{docket(node.label)} · {String(node.properties.outcome)}</span>
        </div>
        <div className="focus-side">
          <Group title="Issues addressed" tone="issue" items={view.issues} onOpen={onOpen} />
          <Group title="Rules applied or cited" tone="authority" items={view.authorities} onOpen={onOpen} />
          <Group title="Decisions cited" tone="cited" items={view.cites} onOpen={onOpen} empty="Cites no other decision in this set." />
        </div>
      </div>
      <details>
        <summary>Passages stored for this decision ({view.passages.length})</summary>
        <ol className="paragraphs">
          {view.passages.map((passage) => (
            <li key={passage.id}><span>{paragraphLabel(passage.id)}</span><p>{String(passage.properties.text)}</p></li>
          ))}
        </ol>
      </details>
    </>
  )
}

export function KnowledgeGraph({ nodes, edges }: { nodes: GraphNode[]; edges: GraphEdge[] }) {
  const [selected, setSelected] = useState('')
  const decisions = useMemo(() => decisionsIn(nodes), [nodes])
  const links = useMemo(() => decisionLinks(nodes, edges), [nodes, edges])
  const current = decisions.find((node) => node.id === selected)

  return (
    <div className="knowledge-graph">
      <div className="toolbar">
        <label>
          Show
          <select value={selected} onChange={(event) => setSelected(event.target.value)}>
            <option value="">All decisions</option>
            {decisions.map((node) => <option key={node.id} value={node.id}>{shortName(node.label)}</option>)}
          </select>
        </label>
        {current ? <button className="ghost" onClick={() => setSelected('')}>Back to all decisions</button> : <Pill>{decisions.length} decisions</Pill>}
      </div>
      {current
        ? <Focus key={current.id} node={current} nodes={nodes} edges={edges} onOpen={setSelected} />
        : <Overview decisions={decisions} links={links} onOpen={setSelected} />}
    </div>
  )
}
