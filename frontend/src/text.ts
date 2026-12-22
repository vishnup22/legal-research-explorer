export const METHOD_NAMES: Record<string, string> = {
  postgres_fts: 'Full-text',
  postgres_pgvector: 'pgvector',
  qdrant_dense: 'Qdrant',
  hybrid: 'Hybrid',
  hybrid_graph: 'Hybrid + graph',
}

/** "MOCK-106, Harquinda Systems (mock)" becomes "Harquinda Systems". */
export function shortName(citation: string): string {
  return citation.replace(/^[^,]*,\s*/, '').replace(/\s*\(mock\)$/, '')
}

export function docket(citation: string): string {
  return citation.split(',')[0]
}

/** "mock-harquinda-c2" becomes "¶ 2". */
export function paragraphLabel(chunkId: string): string {
  return `¶ ${chunkId.match(/-c(\d+)$/)?.[1] ?? '?'}`
}

export function words(value: string): string {
  return value.replaceAll('_', ' ')
}

/** A date and time in the reader's own format, such as "Mar 4, 2:15 PM". */
export function when(value: string | null | undefined): string {
  return value ? new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : ''
}

export function errorText(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}
