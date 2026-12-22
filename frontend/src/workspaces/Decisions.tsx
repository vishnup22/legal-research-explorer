import { useEffect, useState } from 'react'
import { api, type DocumentDetail, type DocumentSummary } from '../api'
import { docket, errorText, shortName, words } from '../text'
import { ErrorNote, Intro, Pill } from '../ui'

export function Decisions() {
  const [documents, setDocuments] = useState<DocumentSummary[]>([])
  const [selected, setSelected] = useState('')
  const [detail, setDetail] = useState<DocumentDetail | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .documents()
      .then((data) => {
        setDocuments(data.documents)
        if (data.documents[0]) setSelected(data.documents[0].id)
      })
      .catch((err: unknown) => setError(errorText(err)))
  }, [])

  useEffect(() => {
    if (!selected) return
    let current = true
    api
      .document(selected)
      .then((data) => { if (current) setDetail(data) })
      .catch((err: unknown) => { if (current) setError(errorText(err)) })
    return () => { current = false }
  }, [selected])

  const text = (key: string) => String(detail?.bundle.document[key] ?? '')

  return (
    <section>
      <Intro title="Decisions">
        Read the mock decisions the way you read any case: the parties, the numbered paragraphs, and what each one cites.
      </Intro>
      <ErrorNote message={error} />
      <div className="reader">
        <nav className="decision-list" aria-label="Decisions">
          {documents.map((document) => (
            <button key={document.id} aria-current={selected === document.id} onClick={() => setSelected(document.id)}>
              <strong>{shortName(document.citation)}</strong>
              <span>{docket(document.citation)} · {document.agency}</span>
              <Pill tone={document.outcome}>{document.outcome}</Pill>
            </button>
          ))}
        </nav>
        {detail ? (
          <article className="panel">
            <h2>{text('title')}</h2>
            <p className="muted">{text('citation')}</p>
            <dl className="facts-line">
              <div><dt>Protester</dt><dd>{text('protester')}</dd></div>
              <div><dt>Agency</dt><dd>{text('agency')}</dd></div>
              <div><dt>Awardee</dt><dd>{text('awardee')}</dd></div>
              <div><dt>Decided</dt><dd>{text('decision_date')}</dd></div>
              <div><dt>Outcome</dt><dd><Pill tone={text('outcome')}>{text('outcome')}</Pill></dd></div>
            </dl>
            <ol className="paragraphs">
              {detail.bundle.paragraphs.map((paragraph) => (
                <li key={paragraph.id}><span>¶ {paragraph.para_index}</span><p>{paragraph.text}</p></li>
              ))}
            </ol>
            <h3>Citations</h3>
            <ul className="citations">
              {detail.bundle.citations.map((citation) => {
                const cited = documents.find((document) => docket(document.citation) === citation.to_citation)
                return (
                  <li key={citation.to_citation}>
                    {cited
                      ? <button className="link" onClick={() => setSelected(cited.id)}>{shortName(cited.citation)}, {citation.to_citation}</button>
                      : <strong>{citation.to_citation}</strong>}
                    <span>{citation.context}</span>
                  </li>
                )
              })}
            </ul>
            <details>
              <summary>How this decision is stored</summary>
              <dl className="readable">
                {detail.bundle.metadata.map((item) => (
                  <div key={item.key}><dt>{words(item.key)}</dt><dd>{item.value}</dd></div>
                ))}
                {detail.bundle.chunks.map((chunk) => (
                  <div key={chunk.id}><dt><code>{chunk.id}</code></dt><dd>{chunk.token_count} words</dd></div>
                ))}
              </dl>
            </details>
          </article>
        ) : error ? null : <p className="muted">Loading the decision…</p>}
      </div>
    </section>
  )
}
