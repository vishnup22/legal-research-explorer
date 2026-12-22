import { useEffect, useState, type FormEvent } from 'react'
import { api, type PipelineRun, type PipelineRunSummary } from '../api'
import { errorText, when, words } from '../text'
import { ErrorNote, Intro, Pill, Readable } from '../ui'

const EXAMPLES = [
  'When may a late proposal still be considered?',
  'Which parties were involved in the Science Agency protest?',
  'Which parties requested relief?',
  'Compare Qdrant and pgvector on price realism',
]

const WORKFLOWS: Record<string, string> = {
  grounded_answer: 'Answer from passages',
  search_comparison: 'Search comparison',
  fact_constrained_review: 'Answer from approved facts',
}

export function AskQuestion() {
  const [question, setQuestion] = useState(EXAMPLES[0])
  const [run, setRun] = useState<PipelineRun | null>(null)
  const [runs, setRuns] = useState<PipelineRunSummary[]>([])
  const [total, setTotal] = useState(0)
  const [openStage, setOpenStage] = useState('routing')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .pipelineRuns(0)
      .then((data) => {
        setRuns(data.runs)
        setTotal(data.total)
      })
      .catch((err: unknown) => setError(errorText(err)))
  }, [])

  async function attempt(work: () => Promise<void>) {
    setBusy(true)
    setError('')
    try {
      await work()
    } catch (err: unknown) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const show = (request: () => Promise<PipelineRun>) =>
    attempt(async () => {
      setRun(await request())
      const data = await api.pipelineRuns(0)
      setRuns(data.runs)
      setTotal(data.total)
    })

  const showOlder = () =>
    attempt(async () => {
      const data = await api.pipelineRuns(runs.length)
      setRuns([...runs, ...data.runs.filter((item) => !runs.some((known) => known.run_id === item.run_id))])
      setTotal(data.total)
    })

  function start(event: FormEvent) {
    event.preventDefault()
    setOpenStage('routing')
    void show(() => api.ask(question))
  }

  function open(id: string) {
    setOpenStage('routing')
    void show(() => api.pipelineRun(id)).then(() => window.scrollTo(0, 0))
  }

  const stage = run?.stages.find((item) => item.stage_id === openStage)
  const reviewed = run?.attorney_review_status === 'reviewed_by_attorney'

  return (
    <section>
      <Intro title="Ask a Question">
        Get a draft answer with its sources, see every step behind it, and record your review. Drafts are assembled from stored passages by a template; no AI model writes them.
      </Intro>
      <form className="toolbar panel" onSubmit={start}>
        <label className="grow">
          Question
          <input value={question} minLength={3} maxLength={800} required onChange={(event) => setQuestion(event.target.value)} />
        </label>
        <button className="primary" disabled={busy}>{busy ? 'Working…' : 'Draft an answer'}</button>
        <p className="examples">
          Try:
          {EXAMPLES.map((example) => (
            <button type="button" className="link" key={example} onClick={() => setQuestion(example)}>{example}</button>
          ))}
        </p>
      </form>
      <ErrorNote message={error} />
      {run ? (
        <>
          <div className="panel">
            <div className="panel-head">
              <h2>{run.question}</h2>
              <Pill tone="workflow">{WORKFLOWS[run.workflow]}</Pill>
              <Pill tone={reviewed ? 'approved' : 'pending'}>
                {reviewed ? `reviewed by ${run.reviewed_by}, ${when(run.reviewed_at)}` : 'awaiting attorney review'}
              </Pill>
              <button className="ghost" disabled={busy} onClick={() => void show(() => api.reviewRun(run.run_id, !reviewed))}>
                {reviewed ? 'Undo review' : 'Mark as reviewed'}
              </button>
            </div>
            <div className="answer">
              {run.answer.split('\n').map((line, index) => (
                <p key={index} className={line.startsWith('- ') ? 'point' : ''}>{line.replace(/^- /, '')}</p>
              ))}
            </div>
          </div>
          <div className="panel">
            <h2>How it got there</h2>
            <ol className="steps">
              {run.stages.map((item) => (
                <li key={item.stage_id}>
                  <button aria-pressed={openStage === item.stage_id} onClick={() => setOpenStage(item.stage_id)}>{item.title}</button>
                </li>
              ))}
            </ol>
            {stage ? (
              <div className="stage">
                <h3>{stage.title}</h3>
                <p className="prose">{stage.explanation}</p>
                <div className="in-out">
                  <div><h4>What went in</h4><Readable value={stage.inputs} /></div>
                  <div><h4>What came out</h4><Readable value={stage.outputs} /></div>
                </div>
                <details>
                  <summary>Technical details ({stage.latency_ms.toFixed(1)} ms)</summary>
                  <pre tabIndex={0}>{JSON.stringify({ inputs: stage.inputs, outputs: stage.outputs }, null, 2)}</pre>
                </details>
              </div>
            ) : null}
          </div>
          <details className="panel">
            <summary>What the terms mean</summary>
            <Readable value={run.distinguishes} />
          </details>
        </>
      ) : null}
      <div className="panel">
        <h2>Saved answers</h2>
        {runs.length ? (
          <>
            <div className="table-scroll" tabIndex={0} role="region" aria-label="Saved answers">
              <table>
                <thead><tr><th>Question</th><th>Type</th><th>Review</th><th>Asked</th></tr></thead>
                <tbody>
                  {runs.map((item) => (
                    <tr key={item.run_id}>
                      <td><button className="link" onClick={() => open(item.run_id)}>{item.question}</button></td>
                      <td>{WORKFLOWS[item.workflow]}</td>
                      <td>{item.reviewed_by ? `reviewed by ${item.reviewed_by}` : words(item.attorney_review_status)}</td>
                      <td>{when(item.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {runs.length < total
              ? <p className="more"><button className="ghost" disabled={busy} onClick={() => void showOlder()}>Show older answers</button> Showing {runs.length} of {total}.</p>
              : null}
          </>
        ) : <p className="muted">No saved answers yet. Every question you ask is kept here.</p>}
      </div>
    </section>
  )
}
