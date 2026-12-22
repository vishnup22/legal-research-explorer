import { useEffect, useState, type FormEvent } from 'react'
import { api, type ComparisonResponse } from '../api'
import { METHOD_NAMES, errorText, paragraphLabel, shortName } from '../text'
import { ErrorNote, Intro, Pill } from '../ui'

export function CompareSearches() {
  const [query, setQuery] = useState('unequal discussions with offerors')
  const [agencies, setAgencies] = useState<string[]>([])
  const [agency, setAgency] = useState('')
  const [outcome, setOutcome] = useState('')
  const [result, setResult] = useState<ComparisonResponse | null>(null)
  const [selected, setSelected] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api
      .documents()
      .then((data) => setAgencies([...new Set(data.documents.map((document) => document.agency))].sort()))
      .catch((err: unknown) => setError(errorText(err)))
  }, [])

  async function run(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const data = await api.compare({ query, top_k: 5, agency: agency || undefined, outcome: outcome || undefined })
      setResult(data)
      setSelected(data.methods.flatMap((method) => method.hits)[0]?.chunk_id ?? '')
    } catch (err: unknown) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const ranks = Math.max(0, ...(result?.methods.map((method) => method.hits.length) ?? []))
  const found = (result?.methods ?? []).flatMap((method) =>
    method.hits.filter((hit) => hit.chunk_id === selected).map((hit) => ({ method, hit })))
  const passage = found[0]?.hit
  const graphReason = found.find(({ hit }) => hit.graph_reason)?.hit.graph_reason

  return (
    <section>
      <Intro title="Compare Searches">
        Ask one question and see which passages five search methods find, and in what order. The databases and
        searches are real; the numbers used for similarity come from a word-based stand-in for an AI embedding model.
      </Intro>
      <form className="toolbar panel" onSubmit={run}>
        <label className="grow">
          Question
          <input value={query} minLength={3} maxLength={500} required onChange={(event) => setQuery(event.target.value)} />
        </label>
        <label>
          Agency
          <select value={agency} onChange={(event) => setAgency(event.target.value)}>
            <option value="">Any agency</option>
            {agencies.map((name) => <option key={name}>{name}</option>)}
          </select>
        </label>
        <label>
          Outcome
          <select value={outcome} onChange={(event) => setOutcome(event.target.value)}>
            <option value="">Any outcome</option>
            <option value="sustained">Sustained</option>
            <option value="denied">Denied</option>
          </select>
        </label>
        <button className="primary" disabled={busy}>{busy ? 'Searching…' : 'Compare'}</button>
      </form>
      <ErrorNote message={error} />
      {result && ranks === 0 ? (
        <p className="panel">
          {result.on_topic
            ? `No passage matches “${result.query}” with these filters. Try fewer filters.`
            : `Nothing in this collection matches “${result.query}”. It covers 8 mock bid protests, for example about late proposals, unequal discussions, and price realism.`}
        </p>
      ) : null}
      {result && ranks > 0 ? (
        <>
          <div className="panel">
            <h2>Results for “{result.query}”</h2>
            <p className="prose">Select a passage to read it and to mark it in every method that found it.</p>
            <div className="table-scroll" tabIndex={0} role="region" aria-label="Results">
              <table className="matrix">
                <thead>
                  <tr>
                    <th scope="col">Rank</th>
                    {result.methods.map((method) => (
                      <th scope="col" key={method.method}>
                        {METHOD_NAMES[method.method]}
                        <span>{method.latency_ms.toFixed(1)} ms · {method.unique_chunk_ids.length} unique</span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {Array.from({ length: ranks }, (_, index) => (
                    <tr key={index}>
                      <th scope="row">{index + 1}</th>
                      {result.methods.map((method) => {
                        const hit = method.hits[index]
                        return (
                          <td key={method.method}>
                            {hit ? (
                              <button className="hit" aria-pressed={hit.chunk_id === selected} onClick={() => setSelected(hit.chunk_id)}>
                                <strong>{shortName(hit.citation)}</strong>
                                <span>{paragraphLabel(hit.chunk_id)}</span>
                                {hit.graph_reason ? <Pill tone="graph">graph link</Pill> : null}
                                {hit.unique_to_method ? <Pill>unique</Pill> : null}
                              </button>
                            ) : null}
                          </td>
                        )
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          {passage ? (
            <div className="panel passage" aria-live="polite">
              <h2>{shortName(passage.citation)}, {paragraphLabel(passage.chunk_id)}</h2>
              <p className="muted">{passage.citation}</p>
              <blockquote>{passage.passage}</blockquote>
              {graphReason ? <p><strong>Why the graph added it.</strong> {graphReason}</p> : null}
              <p>Found by {found.map(({ method, hit }) => `${METHOD_NAMES[method.method]} (rank ${hit.rank})`).join(', ')}.</p>
            </div>
          ) : null}
          <details className="panel">
            <summary>How each method works</summary>
            <dl className="readable">
              {result.methods.map((method) => (
                <div key={method.method}><dt>{method.label}</dt><dd>{method.explanation}</dd></div>
              ))}
            </dl>
            <ul>{result.overlap_notes.map((note) => <li key={note}>{note}</li>)}</ul>
          </details>
        </>
      ) : null}
    </section>
  )
}
