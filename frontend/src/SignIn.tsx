import { useState, type FormEvent } from 'react'
import { api, type Session } from './api'
import { errorText } from './text'
import { ErrorNote } from './ui'
import { WORKSPACES } from './workspaces'

export function SignIn({ session, onSignedIn }: { session: Session; onSignedIn: () => void }) {
  const [name, setName] = useState('')
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api.signIn(name, code)
      onSignedIn()
    } catch (err: unknown) {
      setError(errorText(err))
      setBusy(false)
    }
  }

  return (
    <main className="sign-in">
      <div className="welcome">
        <h1>Legal Research Explorer</h1>
        {session.client_name ? <p className="client">Prepared for {session.client_name}</p> : null}
        <p>See how legal research software stores decisions, searches them, and drafts an answer that an attorney can check.</p>
        <dl>
          {WORKSPACES.map((workspace) => (
            <div key={workspace.id}><dt>{workspace.name}</dt><dd>{workspace.hint}</dd></div>
          ))}
        </dl>
      </div>
      <div>
        <form className="panel" onSubmit={submit}>
          <h2>Sign in</h2>
          <label className="field">
            Your name
            <input value={name} required minLength={2} maxLength={80} autoComplete="name" onChange={(event) => setName(event.target.value)} />
          </label>
          <p className="muted">Your reviews are recorded under this name.</p>
          {session.access_code_required ? (
            <label className="field">
              Access code
              <input type="password" value={code} required autoComplete="current-password" onChange={(event) => setCode(event.target.value)} />
            </label>
          ) : null}
          <ErrorNote message={error} />
          <button className="primary" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
        </form>
        <p className="banner">{session.notice}</p>
      </div>
    </main>
  )
}
