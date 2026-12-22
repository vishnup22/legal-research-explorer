import type { GraphEdge, GraphNode } from './api'

export type DecisionLink = { id: string; from: string; to: string; kind: 'cites' | 'shares'; detail: string }

export type Related = { node: GraphNode; note: string; alsoIn: GraphNode[] }

export type DecisionView = {
  parties: Related[]
  citedBy: Related[]
  issues: Related[]
  authorities: Related[]
  cites: Related[]
  passages: GraphNode[]
}

export function decisionsIn(nodes: GraphNode[]): GraphNode[] {
  return nodes
    .filter((node) => node.kind === 'Decision')
    .sort((a, b) => String(a.properties.docket).localeCompare(String(b.properties.docket)))
}

/** Links between decisions: direct citations, and issues that two decisions both address. */
export function decisionLinks(nodes: GraphNode[], edges: GraphEdge[]): DecisionLink[] {
  const links: DecisionLink[] = edges
    .filter((edge) => edge.relation === 'CITES_DECISION')
    .map((edge) => ({ id: edge.id, from: edge.source, to: edge.target, kind: 'cites', detail: edge.detail ?? '' }))

  const shared = new Map<string, DecisionLink>()
  for (const issue of nodes.filter((node) => node.kind === 'Issue')) {
    const members = edges
      .filter((edge) => edge.relation === 'ADDRESSES' && edge.target === issue.id)
      .map((edge) => edge.source)
      .sort()
    members.forEach((from, index) => {
      for (const to of members.slice(index + 1)) {
        const id = `${from}~${to}`
        const existing = shared.get(id)
        if (existing) existing.detail += `, ${issue.label}`
        else shared.set(id, { id, from, to, kind: 'shares', detail: issue.label })
      }
    })
  }
  return [...links, ...shared.values()]
}

export function viewDecision(id: string, nodes: GraphNode[], edges: GraphEdge[]): DecisionView {
  const byId = new Map(nodes.map((node) => [node.id, node]))
  const dockets = new Set(decisionsIn(nodes).map((node) => String(node.properties.docket)))

  const relate = (edge: GraphEdge, otherId: string): Related[] => {
    const node = byId.get(otherId)
    if (!node) return []
    const alsoIn = edges
      .filter((item) => item.target === otherId && item.source !== id && item.relation === edge.relation)
      .flatMap((item) => byId.get(item.source) ?? [])
      .filter((item) => item.kind === 'Decision')
    return [{ node, note: edge.detail ?? '', alsoIn }]
  }
  const outgoing = (relation: string) =>
    edges.filter((edge) => edge.source === id && edge.relation === relation).flatMap((edge) => relate(edge, edge.target))

  // An authority can be both applied and cited. Show it once, with the reason it is cited.
  const authorities = new Map(outgoing('APPLIES').map((item) => [item.node.label, item]))
  for (const item of outgoing('CITES')) {
    if (dockets.has(item.node.label)) continue // Shown as a cited decision instead.
    const applied = authorities.get(item.node.label)
    authorities.set(item.node.label, applied ? { ...applied, note: item.note } : item)
  }

  const byLabel = (a: Related, b: Related) => a.node.label.localeCompare(b.node.label, undefined, { numeric: true })
  const roles = ['PROTESTER', 'AGENCY', 'AWARDEE']
  return {
    parties: outgoing('INVOLVES').sort((a, b) => roles.indexOf(a.note) - roles.indexOf(b.note)),
    citedBy: edges
      .filter((edge) => edge.relation === 'CITES_DECISION' && edge.target === id)
      .flatMap((edge) => {
        const node = byId.get(edge.source)
        return node ? [{ node, note: edge.detail ?? '', alsoIn: [] }] : []
      }),
    issues: outgoing('ADDRESSES').sort(byLabel),
    authorities: [...authorities.values()].sort(byLabel),
    cites: outgoing('CITES_DECISION').map((item) => ({ ...item, alsoIn: [] })),
    passages: edges
      .filter((edge) => edge.relation === 'PART_OF' && edge.target === id)
      .flatMap((edge) => byId.get(edge.source) ?? [])
      .sort((a, b) => a.id.localeCompare(b.id, undefined, { numeric: true })),
  }
}

type Point = { x: number; y: number }

function crosses(a: Point, b: Point, c: Point, d: Point): boolean {
  const side = (p: Point, q: Point, r: Point) => Math.sign((q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x))
  return side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0
}

function distanceToSegment(p: Point, a: Point, b: Point): number {
  const length = (b.x - a.x) ** 2 + (b.y - a.y) ** 2
  const t = Math.max(0, Math.min(1, ((p.x - a.x) * (b.x - a.x) + (p.y - a.y) * (b.y - a.y)) / length))
  return Math.hypot(p.x - a.x - t * (b.x - a.x), p.y - a.y - t * (b.y - a.y))
}

/**
 * Orders boxes in a grid so that lines between them do not cross or run behind another box.
 * Swaps pairs of boxes while that improves the picture. The same data gives the same picture.
 */
export function arrange(ids: string[], links: DecisionLink[], columns: number): string[] {
  const pairs = [...new Set(links.map((link) => [link.from, link.to].sort().join('\n')))].map((pair) => pair.split('\n'))
  const at = (index: number): Point => ({ x: index % columns, y: Math.floor(index / columns) })

  const cost = (order: string[]): number => {
    const place = new Map(order.map((id, index) => [id, at(index)]))
    const lines = pairs.map(([from, to]) => [place.get(from)!, place.get(to)!] as const)
    let total = 0
    lines.forEach(([a, b], index) => {
      total += Math.hypot(a.x - b.x, a.y - b.y)
      for (const point of place.values()) {
        if (point !== a && point !== b && distanceToSegment(point, a, b) < 0.4) total += 100
      }
      for (const [c, d] of lines.slice(index + 1)) if (crosses(a, b, c, d)) total += 100
    })
    return total
  }

  let best = [...ids]
  let bestCost = cost(best)
  for (let improved = true; improved; ) {
    improved = false
    for (let i = 0; i < best.length; i += 1) {
      for (let j = i + 1; j < best.length; j += 1) {
        const next = [...best]
        ;[next[i], next[j]] = [next[j], next[i]]
        const nextCost = cost(next)
        if (nextCost < bestCost - 1e-9) {
          best = next
          bestCost = nextCost
          improved = true
        }
      }
    }
  }
  return best
}
