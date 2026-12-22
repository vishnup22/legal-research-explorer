import { useEffect, useState } from 'react'
import { api, type EmbeddingDetail, type GraphResponse, type ProjectionResponse, type TablePreview } from '../api'
import { KnowledgeGraph } from '../KnowledgeGraph'
import { ProjectionPlot } from '../ProjectionPlot'
import { errorText, paragraphLabel, shortName, words } from '../text'
import { ErrorNote, Intro, Tabs } from '../ui'

const VIEWS = [
  ['graph', 'Knowledge graph'],
  ['tables', 'Tables'],
  ['vectors', 'Similarity map'],
] as const

export function CaseConnections() {
  const [view, setView] = useState<(typeof VIEWS)[number][0]>('graph')
  return (
    <section>
      <Intro title="Case Connections">
        See how the decisions relate, then look at the same decisions as tables and as numbers.
      </Intro>
      <Tabs label="Stored as" options={VIEWS} value={view} onChange={setView} />
      {view === 'graph' ? <GraphView /> : view === 'tables' ? <TablesView /> : <VectorsView />}
    </section>
  )
}

function GraphView() {
  const [data, setData] = useState<GraphResponse | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api.graph().then(setData).catch((err: unknown) => setError(errorText(err)))
  }, [])
  return (
    <div className="panel">
      <h2>Knowledge graph</h2>
      <ErrorNote message={error} />
      {data ? (
        <>
          <p className="prose">
            Arrows show which decision cites which. Select one to see its parties, issues, rules, and the point each
            case is cited for.
          </p>
          <KnowledgeGraph nodes={data.graph.nodes} edges={data.graph.edges} />
          <details>
            <summary>The databases behind this</summary>
            <p className="prose">{data.explanation}</p>
            <p className="prose">{data.neo4j_explanation}</p>
            <p className="prose">{data.qdrant_explanation}</p>
          </details>
        </>
      ) : error ? null : <p className="muted">Loading the graph…</p>}
    </div>
  )
}

const TABLES = [
  ['documents', 'Documents'],
  ['paragraphs', 'Paragraphs'],
  ['chunks', 'Chunks'],
  ['citations', 'Citations'],
  ['document_metadata', 'Metadata'],
] as const

function TablesView() {
  const [table, setTable] = useState<(typeof TABLES)[number][0]>('documents')
  const [preview, setPreview] = useState<TablePreview | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let current = true
    api
      .table(table)
      .then((data) => { if (current) setPreview(data) })
      .catch((err: unknown) => { if (current) setError(errorText(err)) })
    return () => { current = false }
  }, [table])
  const columns = preview?.rows[0] ? Object.keys(preview.rows[0]) : []

  return (
    <div className="panel">
      <h2>Tables</h2>
      <p className="prose">{preview?.explanations.postgresql}</p>
      <ErrorNote message={error} />
      <Tabs label="Table" options={TABLES} value={table} onChange={setTable} />
      {preview ? (
        <div className="table-scroll tall" tabIndex={0} role="region" aria-label={`${words(preview.table)} rows`}>
          <table>
            <thead><tr>{columns.map((column) => <th key={column}>{words(column)}</th>)}</tr></thead>
            <tbody>
              {preview.rows.map((row, index) => (
                <tr key={index}>{columns.map((column) => <td key={column} className={`col-${column}`}>{String(row[column] ?? '')}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : error ? null : <p className="muted">Loading rows…</p>}
    </div>
  )
}

function VectorsView() {
  const [projection, setProjection] = useState<ProjectionResponse | null>(null)
  const [chunkId, setChunkId] = useState('mock-harquinda-c2')
  const [embedding, setEmbedding] = useState<EmbeddingDetail | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api.projection().then(setProjection).catch((err: unknown) => setError(errorText(err)))
  }, [])
  useEffect(() => {
    let current = true
    api
      .embedding(chunkId)
      .then((data) => { if (current) setEmbedding(data) })
      .catch((err: unknown) => { if (current) setError(errorText(err)) })
    return () => { current = false }
  }, [chunkId])

  const points = projection?.points ?? []
  const stored: number[] = embedding ? JSON.parse(embedding.postgres_pgvector.embedding) : []
  const qdrant = embedding?.qdrant.vector ?? []
  const matching = stored.filter((value, index) => Math.abs(value - qdrant[index]) < 1e-5).length

  return (
    <div className="panel">
      <h2>Similarity map</h2>
      <p className="prose">{projection?.explanation}</p>
      <ErrorNote message={error} />
      <div className="vectors">
        <div>
          {points.length ? (
            <ProjectionPlot
              points={points}
              selected={points.find((point) => point.chunk_id === chunkId) ?? null}
              onSelect={(point) => setChunkId(point.chunk_id)}
            />
          ) : null}
          <p className="legend">
            <span><i className="dot selected" /> selected passage</span>
            <span><i className="dot same" /> same decision</span>
            <span><i className="dot" /> other decisions</span>
          </p>
        </div>
        <div>
          <label className="field">
            Passage
            <select value={chunkId} onChange={(event) => setChunkId(event.target.value)}>
              {points.map((point) => (
                <option key={point.chunk_id} value={point.chunk_id}>{shortName(point.citation)}, {paragraphLabel(point.chunk_id)}</option>
              ))}
            </select>
          </label>
          {embedding ? (
            <>
              <blockquote>{embedding.postgres_pgvector.text}</blockquote>
              <details>
                <summary>The numbers stored for this passage</summary>
                <p>{embedding.explanation}</p>
                <p>{matching} of {stored.length} values match in pgvector and Qdrant. The first 12:</p>
              <table className="numbers">
                <thead><tr><th>Position</th><th>pgvector</th><th>Qdrant</th></tr></thead>
                <tbody>
                  {stored.slice(0, 12).map((value, index) => (
                    <tr key={index}><td>{index + 1}</td><td>{value.toFixed(4)}</td><td>{qdrant[index]?.toFixed(4)}</td></tr>
                  ))}
                </tbody>
              </table>
              </details>
            </>
          ) : error ? null : <p className="muted">Loading the passage…</p>}
        </div>
      </div>
    </div>
  )
}
