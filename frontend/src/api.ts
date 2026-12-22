const API_BASE = import.meta.env.VITE_API_BASE ?? ''

const UNREACHABLE = 'The server is not responding. Wait a minute and try again.'

let signedOut = () => {}

/** Runs when the server says the session has ended, for example after 12 hours. */
export function whenSignedOut(callback: () => void) {
  signedOut = callback
}

async function request<T>(method: 'GET' | 'POST' | 'DELETE', path: string, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}/api${path}`, {
      method,
      headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new Error(UNREACHABLE)
  }
  const data = (await response.json().catch(() => null)) as (T & { detail?: string }) | null
  if (response.ok && data) return data
  if (response.status === 401) signedOut()
  throw new Error(data?.detail ?? UNREACHABLE)
}

type FactUpdate = { record: FactRecord; history: SavedReview[] }

export const api = {
  session: () => request<Session>('GET', '/session'),
  signIn: (name: string, accessCode: string) => request('POST', '/session', { name, access_code: accessCode }),
  signOut: () => request('DELETE', '/session'),
  documents: () => request<{ documents: DocumentSummary[] }>('GET', '/documents'),
  document: (id: string) => request<DocumentDetail>('GET', `/documents/${id}`),
  table: (name: string) => request<TablePreview>('GET', `/database/tables/${name}`),
  embedding: (chunkId: string) => request<EmbeddingDetail>('GET', `/database/embeddings/${chunkId}`),
  projection: () => request<ProjectionResponse>('GET', '/database/projection'),
  graph: () => request<GraphResponse>('GET', '/database/graph'),
  compare: (body: CompareBody) => request<ComparisonResponse>('POST', '/search/compare', body),
  ask: (question: string) => request<PipelineRun>('POST', '/pipeline/run', { question }),
  pipelineRuns: (offset: number) =>
    request<{ runs: PipelineRunSummary[]; total: number }>('GET', `/pipeline?offset=${offset}`),
  pipelineRun: (id: string) => request<PipelineRun>('GET', `/pipeline/${id}`),
  reviewRun: (id: string, reviewed: boolean) => request<PipelineRun>('POST', `/pipeline/${id}/review`, { reviewed }),
  facts: () => request<FactUpdate>('GET', '/facts'),
  reviewFact: (body: { item_id: string; approval: string; statement: string }) =>
    request<{ record: FactRecord }>('POST', '/facts/review', body),
  freezeFacts: () => request<FactUpdate>('POST', '/facts/freeze'),
  reopenFacts: () => request<FactUpdate>('POST', '/facts/reopen'),
  newFactReview: () => request<FactUpdate>('POST', '/facts/new-review'),
  savedReview: (id: string) => request<{ record: FactRecord }>('GET', `/facts/history/${encodeURIComponent(id)}`),
  benchmark: () => request<BenchmarkReport>('POST', '/benchmarks/run'),
}

export type Session = {
  name: string | null
  access_code_required: boolean
  client_name: string
  notice: string
  limitations: string[]
}

export type DocumentSummary = {
  id: string
  citation: string
  title: string
  agency: string
  outcome: string
  protester: string
  decision_date: string
}

export type DocumentDetail = {
  bundle: {
    document: Record<string, unknown>
    paragraphs: Array<{ id: string; para_index: number; text: string }>
    chunks: Array<{ id: string; chunk_index: number; text: string; token_count: number; embedding: string }>
    citations: Array<{ to_citation: string; context: string }>
    metadata: Array<{ key: string; value: string }>
  }
}

export type TablePreview = {
  table: string
  rows: Array<Record<string, unknown>>
  explanations: Record<string, string>
}

export type EmbeddingDetail = {
  chunk_id: string
  postgres_pgvector: { embedding: string; text: string; citation: string }
  qdrant: { vector: number[]; payload: Record<string, unknown> }
  explanation: string
}

export type ProjectionResponse = {
  explanation: string
  points: Array<{ chunk_id: string; document_id: string; citation: string; x: number; y: number; preview: string }>
}

export type GraphNode = {
  id: string
  label: string
  kind: string
  properties: Record<string, unknown>
}

export type GraphEdge = {
  id: string
  source: string
  target: string
  relation: string
  detail: string | null
}

export type GraphResponse = {
  explanation: string
  qdrant_explanation: string
  neo4j_explanation: string
  graph: {
    nodes: GraphNode[]
    edges: GraphEdge[]
  }
}

export type CompareBody = {
  query: string
  top_k: number
  agency?: string
  outcome?: string
  document_id?: string
  issue?: string
}

export type SearchHit = {
  rank: number
  chunk_id: string
  citation: string
  title: string
  passage: string
  score: number
  unique_to_method: boolean
  graph_reason?: string | null
}

export type ComparisonResponse = {
  query: string
  on_topic: boolean
  overlap_notes: string[]
  methods: Array<{
    method: string
    label: string
    explanation: string
    latency_ms: number
    hits: SearchHit[]
    unique_chunk_ids: string[]
  }>
}

export type PipelineRunSummary = {
  run_id: string
  created_at: string
  question: string
  workflow: string
  attorney_review_status: string
  reviewed_by: string | null
}

export type PipelineRun = {
  run_id: string
  question: string
  workflow: string
  answer: string
  citations: string[]
  attorney_review_status: string
  reviewed_by: string | null
  reviewed_at: string | null
  verification: Record<string, unknown>
  distinguishes: Record<string, string>
  stages: Array<{
    stage_id: string
    title: string
    explanation: string
    inputs: Record<string, unknown>
    outputs: Record<string, unknown>
    latency_ms: number
  }>
}

export type FactItem = {
  id: string
  label: string
  category: string
  statement: string
  status: string
  approval: string
  reviewed_by: string | null
  validation_issues: string[]
  source_chunk_ids: string[]
}

export type FactRecord = {
  case_id: string
  citation: string
  items: FactItem[]
  conclusions: Array<{
    id: string
    statement: string
    supported: boolean
    invalidation_reason: string | null
    depends_on_fact_ids: string[]
    depends_on_authority_ids: string[]
    kind: string
  }>
  frozen: boolean
  frozen_by: string | null
  frozen_at: string | null
  reopened_by?: string | null
  reopened_at?: string | null
}

/** A permanent copy of a fact review: frozen by an attorney, or closed by starting a new one. */
export type SavedReview = {
  id: string
  kind: 'frozen' | 'closed'
  saved_at: string
  reviewers: string[]
  approved: number
  rejected: number
  total: number
}

export type BenchmarkReport = {
  run_id: string
  corpus_size_chunks: number
  notes: string[]
  methods: Array<{
    method: string
    metrics: Array<{ name: string; value: number; unit: string }>
    per_query: Array<Record<string, unknown>>
  }>
}
