import { useEffect, useRef, useState } from 'react'
import { api, type FactItem, type FactRecord, type SavedReview } from '../api'
import { errorText, paragraphLabel, when } from '../text'
import { ErrorNote, Intro, Pill } from '../ui'

const CATEGORIES: Array<[string, string]> = [
  ['party', 'Parties'],
  ['requested_relief', 'Requested relief'],
  ['established_fact', 'Established facts'],
  ['asserted_fact', 'Asserted facts'],
  ['disputed_fact', 'Disputed facts'],
  ['supporting_evidence', 'Supporting evidence'],
  ['legal_claim', 'Legal claims'],
  ['argument', 'Arguments'],
  ['counterargument', 'Counterarguments'],
]

type Update = { record: FactRecord; history?: SavedReview[] }

export function FactReview() {
  const [record, setRecord] = useState<FactRecord | null>(null)
  const [history, setHistory] = useState<SavedReview[]>([])
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [saved, setSaved] = useState<{ review: SavedReview; record: FactRecord } | null>(null)
  const [error, setError] = useState('')
  // Changes are sent one at a time, so the newest answer is always the one on screen.
  const queue = useRef(Promise.resolve())

  useEffect(() => {
    api
      .facts()
      .then((data) => {
        setRecord(data.record)
        setHistory(data.history)
      })
      .catch((err: unknown) => setError(errorText(err)))
  }, [])

  const items = record?.items ?? []
  const unsaved = items.some((item) => drafts[item.id] !== undefined && drafts[item.id].trim() !== item.statement)
  useEffect(() => {
    if (!unsaved) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [unsaved])

  function update(send: () => Promise<Update>, done?: () => void) {
    queue.current = queue.current.then(async () => {
      setError('')
      try {
        const data = await send()
        setRecord(data.record)
        if (data.history) setHistory(data.history)
        done?.()
      } catch (err: unknown) {
        setError(errorText(err))
      }
    })
  }

  function open(review: SavedReview) {
    setError('')
    api
      .savedReview(review.id)
      .then((data) => {
        setSaved({ review, record: data.record })
        window.scrollTo(0, 0)
      })
      .catch((err: unknown) => setError(errorText(err)))
  }

  if (saved) {
    return (
      <section>
        <Intro title="Fact Review">
          {describe(saved.review)} on {when(saved.review.saved_at)}. This copy is permanent and cannot be changed.
        </Intro>
        <button className="ghost back" onClick={() => setSaved(null)}>Back to the current review</button>
        <div className="fact-layout">
          <Facts record={saved.record} />
          <aside className="panel conclusions">
            <h2>What the record supported</h2>
            <Conclusions record={saved.record} />
          </aside>
        </div>
      </section>
    )
  }

  const reviewed = items.filter((item) => item.approval === 'approved' || item.approval === 'rejected').length

  return (
    <section>
      <Intro title="Fact Review">
        Approve each fact before anything relies on it. Claims and disputed points stay labeled apart from established facts. Edited wording is checked against the decision by fixed rules, not by an AI model.
      </Intro>
      <ErrorNote message={error} />
      {record ? (
        <div className="fact-layout">
          <Facts
            record={record}
            drafts={drafts}
            onDraft={(id, text) => setDrafts((current) => ({ ...current, [id]: text }))}
            onReview={(item, approval) => {
              const statement = drafts[item.id]?.trim() ?? item.statement
              update(
                () => api.reviewFact({ item_id: item.id, approval, statement }),
                // Show the saved wording again, unless it was edited while the change was being saved.
                () => setDrafts((current) => {
                  const { [item.id]: draft, ...others } = current
                  return draft === undefined || draft.trim() === statement ? others : current
                }),
              )
            }}
          />
          <aside className="panel conclusions">
            <h2>What the record supports</h2>
            <p className="muted">{record.citation}</p>
            <progress max={items.length} value={reviewed} aria-label="Facts reviewed" />
            <p>{reviewed} of {items.length} facts reviewed</p>
            {record.frozen ? (
              <p className="notice">Frozen by {record.frozen_by}, {when(record.frozen_at)}. A permanent copy is saved below.</p>
            ) : record.reopened_by ? (
              <p className="notice">Reopened by {record.reopened_by}, {when(record.reopened_at)}. The frozen copy is kept below.</p>
            ) : null}
            <div className="panel-actions">
              {record.frozen
                ? <button className="ghost" onClick={() => update(api.reopenFacts)}>Reopen for changes</button>
                : <button className="primary" disabled={reviewed < items.length || unsaved} onClick={() => update(api.freezeFacts)}>Freeze the record</button>}
              <button className="ghost" onClick={() => update(api.newFactReview, () => setDrafts({}))}>Start a new review</button>
            </div>
            {unsaved && reviewed === items.length ? <p className="muted">Approve or undo your edits before you freeze the record.</p> : null}
            <Conclusions record={record} />
            <h3>Saved reviews</h3>
            {history.length ? (
              <ul className="saved-reviews">
                {history.map((review) => (
                  <li key={review.id}>
                    <button className="link" onClick={() => open(review)}>{describe(review)}, {when(review.saved_at)}</button>
                    <span className="muted">{review.approved} approved, {review.rejected} rejected of {review.total}</span>
                  </li>
                ))}
              </ul>
            ) : <p className="muted">None yet. Freezing a record, or starting a new review, keeps a copy here.</p>}
          </aside>
        </div>
      ) : error ? null : <p className="muted">Loading the facts…</p>}
    </section>
  )
}

function describe(review: SavedReview): string {
  return `${review.kind === 'frozen' ? 'Frozen' : 'Closed'}${review.reviewers.length ? `, reviewed by ${review.reviewers.join(', ')}` : ''}`
}

function Facts({ record, drafts = {}, onDraft, onReview }: {
  record: FactRecord
  drafts?: Record<string, string>
  onDraft?: (id: string, text: string) => void
  onReview?: (item: FactItem, approval: string) => void
}) {
  const locked = record.frozen || !onReview

  const card = (item: FactItem) => {
    const draft = drafts[item.id] ?? item.statement
    const blank = !draft.trim()
    const edited = draft.trim() !== item.statement
    return (
      <article className={`fact ${item.validation_issues.length ? 'mismatch' : ''}`} key={item.id} aria-label={item.label}>
        <h3>{item.label}</h3>
        {locked ? <p className="statement">{item.statement}</p> : (
          <textarea
            aria-label={`Wording of ${item.label}`}
            value={draft}
            rows={2}
            maxLength={2000}
            onChange={(event) => onDraft?.(item.id, event.target.value)}
          />
        )}
        {blank ? <p className="error">A fact cannot be blank. To leave it out, undo the edit and reject it.</p> : null}
        {item.validation_issues.map((issue) => <p className="error" key={issue}>Does not match the decision: {issue}</p>)}
        <div className="fact-foot">
          <Pill tone={item.approval}>{item.approval}</Pill>
          <span className="muted">
            {item.status}, from {item.source_chunk_ids.map(paragraphLabel).join(' and ')}
            {item.reviewed_by ? `. Reviewed by ${item.reviewed_by}` : ''}
          </span>
          {locked ? null : (
            <span className="actions">
              {edited ? <button className="ghost" onClick={() => onDraft?.(item.id, item.statement)}>Undo edit</button> : null}
              {edited && !blank ? <button className="ghost" onClick={() => onReview?.(item, 'revised')}>Save for later</button> : null}
              <button className="ghost" disabled={blank} onClick={() => onReview?.(item, 'rejected')}>Reject</button>
              <button className={item.approval === 'approved' && !edited ? 'ghost' : 'primary'} disabled={blank} onClick={() => onReview?.(item, 'approved')}>Approve</button>
            </span>
          )}
        </div>
      </article>
    )
  }

  return (
    <div>
      {CATEGORIES.map(([category, title]) => {
        const group = record.items.filter((item) => item.category === category)
        return group.length ? <section key={category} className="fact-group"><h2>{title}</h2>{group.map(card)}</section> : null
      })}
    </div>
  )
}

function Conclusions({ record }: { record: FactRecord }) {
  const facts = new Map(record.items.map((item) => [item.id, item]))
  return (
    <ul className="conclusion-list" aria-live="polite">
      {record.conclusions.map((conclusion) => (
        <li key={conclusion.id}>
          <Pill tone={conclusion.supported ? 'approved' : 'plain'}>{conclusion.supported ? 'supported' : 'withheld'}</Pill>
          <p>{conclusion.statement}</p>
          {conclusion.invalidation_reason ? <p className="reason">{conclusion.invalidation_reason}</p> : null}
          {conclusion.depends_on_fact_ids.some((id) => facts.has(id)) ? (
            <details>
              <summary>Facts and authorities it needs</summary>
              <ul>
                {conclusion.depends_on_fact_ids.map((id) => (
                  <li key={id}><strong>{facts.get(id)?.label}</strong> {facts.get(id)?.statement}</li>
                ))}
                {conclusion.depends_on_authority_ids.map((id) => <li key={id}>{id}</li>)}
              </ul>
            </details>
          ) : null}
        </li>
      ))}
    </ul>
  )
}
