import { useCallback, useEffect, useState } from 'react'
import { api, whenSignedOut, type Session } from './api'
import { SignIn } from './SignIn'
import { errorText } from './text'
import { ErrorNote } from './ui'
import { WORKSPACES, workspaceInAddress } from './workspaces'

export default function App() {
  const [session, setSession] = useState<Session | null>(null)
  const [error, setError] = useState('')

  const load = useCallback(() => {
    api
      .session()
      .then((data) => {
        setError('')
        setSession(data)
      })
      .catch((err: unknown) => setError(errorText(err)))
  }, [])

  useEffect(() => {
    load()
    whenSignedOut(load)
  }, [load])

  if (!session) {
    return (
      <main className="sign-in">
        {error
          ? <div className="panel"><ErrorNote message={error} /><button className="primary" onClick={load}>Try again</button></div>
          : <p className="muted">Loading…</p>}
      </main>
    )
  }
  return session.name ? <Explorer session={session} onSignOut={load} /> : <SignIn session={session} onSignedIn={load} />
}

function Explorer({ session, onSignOut }: { session: Session; onSignOut: () => void }) {
  const [current, setCurrent] = useState(workspaceInAddress)
  // A workspace stays loaded after the first visit, so switching away does not lose any work.
  const [visited, setVisited] = useState([current])
  if (!visited.includes(current)) setVisited([...visited, current])

  useEffect(() => {
    const follow = () => setCurrent(workspaceInAddress())
    window.addEventListener('hashchange', follow)
    return () => window.removeEventListener('hashchange', follow)
  }, [])

  useEffect(() => {
    document.title = `${WORKSPACES.find(({ id }) => id === current)?.name} · Legal Research Explorer`
    window.scrollTo(0, 0)
  }, [current])

  return (
    <div className="app">
      <aside className="rail">
        <p className="brand">Legal Research Explorer</p>
        {session.client_name ? <p>Prepared for {session.client_name}</p> : null}
        <nav aria-label="Workspaces">
          {WORKSPACES.map(({ id, name, hint }) => (
            <a key={id} href={`#${id}`} aria-current={current === id ? 'page' : undefined}>
              {name}
              <span>{hint}</span>
            </a>
          ))}
        </nav>
        <div className="account">
          <p>Signed in as <strong>{session.name}</strong></p>
          <button className="link" onClick={() => void api.signOut().then(onSignOut, onSignOut)}>Sign out</button>
        </div>
      </aside>
      <main className="main">
        <div className="banner">
          <p>{session.notice}</p>
          <details>
            <summary>Limitations of this demonstration</summary>
            <ul>{session.limitations.map((item) => <li key={item}>{item}</li>)}</ul>
          </details>
        </div>
        {WORKSPACES.filter(({ id }) => visited.includes(id)).map(({ id, Workspace }) => (
          <div key={id} hidden={id !== current}><Workspace /></div>
        ))}
      </main>
    </div>
  )
}
