import { useState } from 'react'
import { api, type BenchmarkReport } from '../api'
import { METHOD_NAMES, errorText } from '../text'
import { ErrorNote, Intro } from '../ui'

// Plain names, with what each number means.
const SCORES: Record<string, [string, string]> = {
  'recall@k': ['Recall, all questions', 'Share of the relevant passages that were found'],
  'recall@k (direct questions)': ['Recall, direct questions', 'The answer is in one decision'],
  'recall@k (cited-authority questions)': ['Recall, cited-authority questions', 'The answer also needs a decision that the first one cites'],
  'precision@k': ['Precision', 'Relevant results out of 5'],
  mrr: ['Mean reciprocal rank', 'How early the first relevant passage appears'],
  'ndcg@k': ['nDCG', 'How well the best passages are placed first'],
}
const COSTS: Record<string, [string, string]> = {
  mean_latency_ms: ['Mean latency', 'For one search on this computer. Lower is better'],
  memory_mb: ['Memory in use', 'The application, not the databases. The same for every method'],
}

export function SearchAccuracy() {
  const [report, setReport] = useState<BenchmarkReport | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function run() {
    setBusy(true)
    setError('')
    try {
      setReport(await api.benchmark())
    } catch (err: unknown) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const rows = (names: Record<string, [string, string]>, markBest: boolean) =>
    Object.entries(names).map(([name, [title, meaning]]) => {
      const metrics = (report?.methods ?? []).map((method) => method.metrics.find((metric) => metric.name === name))
      const best = Math.max(...metrics.map((metric) => metric?.value ?? 0))
      return (
        <tr key={name}>
          <th scope="row">{title}<span>{meaning}</span></th>
          {metrics.map((metric, index) => (
            <td key={index} className={markBest && metric?.value === best ? 'best' : ''}>
              {metric ? `${metric.value.toFixed(metric.unit ? 1 : 2)} ${metric.unit}`.trim() : null}
            </td>
          ))}
        </tr>
      )
    })

  const effects = report?.notes.filter((note) => note.startsWith('Adding the knowledge graph')) ?? []

  return (
    <section>
      <Intro title="Search Accuracy">
        Ten questions with known answers show how much each search method finds in this mock collection.
      </Intro>
      <button className="primary" disabled={busy} onClick={() => void run()}>{busy ? 'Measuring…' : 'Measure accuracy'}</button>
      <ErrorNote message={error} />
      {report ? (
        <>
          <div className="panel">
            <h2>Five methods, {report.methods[0].per_query.length} questions, {report.corpus_size_chunks} passages</h2>
            <p className="prose">Scores run from 0 to 1, and higher is better. The best score in each row is marked.</p>
            <div className="table-scroll" tabIndex={0} role="region" aria-label="Scores">
              <table className="benchmark">
                <thead>
                  <tr>
                    <th scope="col">Measure</th>
                    {report.methods.map((method) => <th scope="col" key={method.method}>{METHOD_NAMES[method.method]}</th>)}
                  </tr>
                </thead>
                <tbody>{rows(SCORES, true)}</tbody>
                <tbody>{rows(COSTS, false)}</tbody>
              </table>
            </div>
          </div>
          <div className="panel">
            <h2>What to take from this</h2>
            {effects.map((note) => <p key={note}><strong>{note}</strong></p>)}
            <ul className="prose">{report.notes.filter((note) => !effects.includes(note)).map((note) => <li key={note}>{note}</li>)}</ul>
          </div>
        </>
      ) : null}
    </section>
  )
}
