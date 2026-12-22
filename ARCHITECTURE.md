# Architecture

Legal Research Explorer is five containers started by `docker-compose.yml`. Everything runs on one computer; nothing calls an outside service.

```
Browser ──> frontend (nginx, port 8080) ──/api/──> backend (FastAPI, port 8000)
                                                     ├── PostgreSQL 16 + pgvector  (decisions, full-text, vectors, saved work)
                                                     ├── Qdrant 1.13               (the same vectors, for comparison)
                                                     └── Neo4j 5.26                (the knowledge graph)
```

## Containers

| Container | What it does |
| --- | --- |
| `frontend` | nginx serves the React application and forwards `/api/` to the backend. It sets a Content-Security-Policy and passes the visitor's address in `X-Real-IP` for the sign-in limit. |
| `backend` | One FastAPI process (Python 3.12). It loads the collection at startup, answers the API, and keeps sign-in sessions in memory. |
| `postgres` | `pgvector/pgvector:pg16`. The decisions as rows, full-text and vector indexes, and all saved work. |
| `qdrant` | `qdrant/qdrant:v1.13.6`. A second home for the same passage vectors, searched over gRPC. |
| `neo4j` | `neo4j:5.26-community`. Decisions, parties, issues, rules, and passages as a graph. |

Every port is published on 127.0.0.1 only, except the application port, which follows `BIND_ADDRESS`. The backend refuses to start if `BIND_ADDRESS` lets other computers connect and no `ACCESS_CODE` is set.

## Startup

1. The backend waits for each database to answer (about 90 seconds at most).
2. It creates the PostgreSQL tables if they are missing.
3. It loads the 8 mock decisions (`backend/app/corpus/mock.py`) into all three databases, replacing what was there: PostgreSQL in one transaction, the Qdrant collection rebuilt, the Neo4j graph rebuilt in one transaction. The saved-work tables are never touched.
4. It runs one comparison search so that the first search a person makes is not slowed by query planning.

## Data

**PostgreSQL**

| Table | Contents |
| --- | --- |
| `documents` | One row per decision: citation, docket, date, agency, parties, outcome, issues, rules, full text |
| `paragraphs` | The numbered paragraphs |
| `chunks` | One passage per paragraph, with a 48-number vector (`vector(48)`, HNSW index) and a generated `tsvector` (GIN index) |
| `citations` | What each decision cites, and for what point |
| `document_metadata` | Key and value pairs, such as "data: mock" |
| `fact_records` | The current fact review, and permanent copies (frozen or closed reviews) |
| `pipeline_runs` | Every answer from Ask a Question, with each step and its review status |

There are no schema migrations. Tables are created when missing and never altered.

**Qdrant.** Collection `mock_passages`: 40 points, 48 dimensions, cosine distance, with the citation, passage, agency, outcome, and issues as payload for filtering.

**Neo4j.** Nodes `Decision`, `Party`, `Issue`, `Authority`, `CitationTarget`, and `Chunk`. Relationships `INVOLVES` (with the party's role), `APPLIES`, `ADDRESSES`, `CITES` (to any cited target, with the point it is cited for), `CITES_DECISION` (between two decisions in the collection), and `PART_OF` (passage to decision).

**Embeddings.** `backend/app/embeddings/mock.py` turns text into 48 numbers with a fixed rule: 16 positions count legal phrases (such as "late", "discussions", "conflict"), and 32 are a hash of the remaining words. It is repeatable and does not understand meaning. PostgreSQL and Qdrant store the same numbers.

## Search methods

All five search the same 40 passages, take the same filters (agency, outcome, decision, issue), and return at most the same number of results (`top_k`).

| Method | How |
| --- | --- |
| Full-text | `plainto_tsquery` with its words joined by OR, ranked by `ts_rank_cd` |
| pgvector | Cosine distance in PostgreSQL. Passages with no similarity are left out |
| Qdrant | The same search in Qdrant, with the same cut-off |
| Hybrid | Reciprocal rank fusion (k = 60) of full-text and pgvector, each taking max(3 × top_k, 10) candidates |
| Hybrid + graph | Keeps the best 3 of 5 hybrid results (top_k × 3/5) and fills up to 2 places from Neo4j: first decisions the top results cite, searched for the point they are cited for; then decisions that share an issue. Weaker hybrid results fill any place left |

A question that shares less than half of its meaningful words with the collection returns no results instead of the nearest unrelated passages.

## Ask a Question

`backend/app/services/pipeline.py` chooses one of three workflows with whole-word rules:

| Workflow | When | Steps |
| --- | --- | --- |
| Search comparison | The question compares search methods | All five searches on the topic, overlap, citation check, review |
| Answer from approved facts | The question is about facts, parties, or relief in Harquinda Systems | Read the fact record, keep approved facts that still match the decision, apply conclusions, check sources, review |
| Answer from passages | Anything else | Embed, hybrid search, graph search, select 5 passages, fill the template, check citations, review |

A question that names one decision by docket, party, or agency is limited to that decision. Each run, with every step's inputs, outputs, and timing, is saved in `pipeline_runs`. Marking a run as reviewed records the signed-in name and the time; it can be undone.

## Fact Review

`backend/app/services/facts.py` and `validation.py`. The record has 13 facts from MOCK-106. A conclusion is supported only when every fact it needs is approved and:

- the fact's wording still matches its cited paragraph in times, numbers, names, negatives, qualifiers ("asserts", "disputed", "only", and others), and word order; and
- the facts still say what the conclusion assumes, for example that receipt was after the deadline.

Each change locks the record (`SELECT … FOR UPDATE`), so changes made at the same moment are all kept. Freezing saves a permanent copy in the same transaction. Starting a new review saves the old one if any work was done.

## Sign-in

The name typed at sign-in is recorded on every review. A session is a signed cookie (HMAC-SHA256, key made at startup) that is HTTP-only and SameSite=Strict, lasts 12 hours, and ends on the server at sign-out. With `ACCESS_CODE` set, 10 wrong codes in 15 minutes from one address block that address, even with the right code, until the oldest of those attempts is 15 minutes old. Restarting the backend signs everyone out.

## API

All paths except `/api/health` and `/api/session` need a signed-in session.

| Method and path | Purpose |
| --- | --- |
| `GET /api/health` | Each database's status, and what was loaded |
| `GET, POST, DELETE /api/session` | Who is signed in; sign in; sign out |
| `GET /api/documents`, `GET /api/documents/{id}` | Decisions, and one decision with its paragraphs, passages, citations, and metadata |
| `GET /api/database/tables/{name}` | Up to 50 rows of one of five allowed tables |
| `GET /api/database/embeddings/{chunk_id}` | One passage's vector from pgvector and from Qdrant |
| `GET /api/database/projection` | All passages flattened to 2 dimensions (PCA) |
| `GET /api/database/graph` | The knowledge graph |
| `POST /api/search/compare` | Run all five searches |
| `POST /api/pipeline/run`, `GET /api/pipeline`, `GET /api/pipeline/{id}`, `POST /api/pipeline/{id}/review` | Ask a question; list, open, and review saved answers |
| `GET /api/facts`, `POST /api/facts/review`, `/freeze`, `/reopen`, `/new-review`, `GET /api/facts/history/{id}` | Fact Review |
| `POST /api/benchmarks/run` | Search Accuracy |

## Tests

| Suite | Where | What |
| --- | --- | --- |
| Unit | `backend/tests/*.py` | Metrics, embeddings, rank fusion, routing, fact checks, mock-data rules, sign-in and limits |
| Integration | `backend/tests/integration/` | Every API path against live PostgreSQL, Qdrant, and Neo4j, including persistence across a restart and the published benchmark scores |
| Browser | `frontend/e2e/` | Every workspace in Chromium, including layout at phone width |
| Static | CI | ruff, mypy (strict), bandit, pip-audit, oxlint, TypeScript, npm audit |

Integration and browser tests run only on the separate stack in `docker-compose.test.yml`, which has its own volumes, so they never change saved reviews.
