import { AskQuestion } from './AskQuestion'
import { CaseConnections } from './CaseConnections'
import { CompareSearches } from './CompareSearches'
import { Decisions } from './Decisions'
import { FactReview } from './FactReview'
import { SearchAccuracy } from './SearchAccuracy'

export const WORKSPACES = [
  { id: 'decisions', name: 'Decisions', hint: 'Read the mock cases', Workspace: Decisions },
  { id: 'connections', name: 'Case Connections', hint: 'Who cites whom, and why', Workspace: CaseConnections },
  { id: 'compare', name: 'Compare Searches', hint: 'One question, five methods', Workspace: CompareSearches },
  { id: 'ask', name: 'Ask a Question', hint: 'A cited draft, step by step', Workspace: AskQuestion },
  { id: 'facts', name: 'Fact Review', hint: 'Approve facts before analysis', Workspace: FactReview },
  { id: 'accuracy', name: 'Search Accuracy', hint: 'Which method finds more', Workspace: SearchAccuracy },
]

export function workspaceInAddress(): string {
  const id = window.location.hash.slice(1)
  return WORKSPACES.some((workspace) => workspace.id === id) ? id : WORKSPACES[0].id
}
