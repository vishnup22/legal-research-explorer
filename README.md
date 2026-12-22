# Legal Research Explorer

A hands-on demonstration, for attorneys, of how legal research software stores court decisions, searches them, and drafts an answer that an attorney checks before it is used.

> **All data is mock data.** Every case, company, agency, and rule is invented. Nothing here is legal authority, and nothing may be cited.

Built with PostgreSQL + pgvector, Qdrant, Neo4j, FastAPI, and React, all started by Docker Compose.

## Quick start

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) with about 2 GB of free memory.

```powershell
git clone <this repository>
cd <repository folder>
docker compose up -d --build --wait
```

Open **http://localhost:8080** and sign in with your name. The first start takes a few minutes; later starts take under a minute.

To stop: `docker compose down` (keeps saved reviews). `docker compose down -v` **deletes** them.

## The six workspaces

| Workspace | What it shows |
| --- | --- |
| **Decisions** | The 8 mock bid protest decisions, paragraph by paragraph, with their citations |
| **Case Connections** | Which decision cites which, plus the same data as tables and as a similarity map |
| **Compare Searches** | One question answered by five search methods side by side |
| **Ask a Question** | A draft answer with its sources, every step behind it, and attorney review |
| **Fact Review** | Facts an attorney approves before any conclusion may rely on them |
| **Search Accuracy** | How much each search method finds on 10 questions with known answers |

`PRESENTATION.md` is a five-minute walkthrough. `ARCHITECTURE.md` explains how the parts fit together.

## What is real and what is simulated

| Part | Status |
| --- | --- |
| Decisions, parties, agencies, rules | **Invented** for this demonstration |
| Full-text search, pgvector, Qdrant, Neo4j | **Real** live database queries |
| Embeddings (the numbers used for similarity) | **Simulated** by a word-based rule, not an AI model |
| Draft answers | **Simulated** by a template that copies stored passages. No AI model is used |
| Choosing a workflow, checking fact wording | **Rules**, not an understanding of language |
| Saved answers, reviews, and frozen records | **Real**, stored in PostgreSQL and kept across restarts |
| Reviewer identity | **Not verified**: the name typed at sign-in is recorded as given |

## Search accuracy

Scores for 5 results per question. They are the same on every run, and a test checks them.

| Measure | Full-text | pgvector | Qdrant | Hybrid | Hybrid + graph |
| --- | --- | --- | --- | --- | --- |
| Recall, all 10 questions | 0.57 | 0.67 | 0.67 | 0.60 | 0.63 |
| Recall, 5 direct questions | 0.80 | 0.87 | 0.87 | 0.87 | 0.73 |
| Recall, 5 cited-authority questions | 0.33 | 0.47 | 0.47 | 0.33 | 0.53 |
| Precision (relevant results out of 5) | 0.32 | 0.38 | 0.38 | 0.34 | 0.36 |
| Mean reciprocal rank | 0.61 | 0.88 | 0.88 | 0.64 | 0.67 |
| nDCG | 0.47 | 0.62 | 0.62 | 0.51 | 0.52 |

On this small collection, similarity search alone scores best on most measures. The knowledge graph helps on questions that need a cited decision and costs some recall on direct ones. Ten questions on 40 invented passages cannot predict results on real decisions.

## Settings (optional)

Copy `.env.example` to `.env`, edit it, and start again.

- `CLIENT_NAME` shows "Prepared for ..." on the sign-in page.
- `ACCESS_CODE` requires a code at sign-in (at least 8 characters). Ten wrong codes in 15 minutes lock that computer out for a while.
- `BIND_ADDRESS=0.0.0.0` lets other computers connect. It requires `ACCESS_CODE`. Use an HTTPS proxy on any network you do not control.
- Database passwords must be set before the first start.

All database ports listen on this computer only.

## Tests

Tests run on a separate stack with its own data, so they never touch saved reviews. The browser tests need Node.js 22.

```powershell
docker compose -f docker-compose.yml -f docker-compose.test.yml up -d --build --wait
docker compose -f docker-compose.yml -f docker-compose.test.yml exec backend sh -c "ruff check app tests && mypy app && bandit -q -r app && pytest -q"
cd frontend
npm ci
npm run lint
npm run build
npx playwright install chromium-headless-shell
npm run test:e2e
cd ..
# Keep both -f options here. Without them, -v deletes the application's saved reviews.
docker compose -f docker-compose.yml -f docker-compose.test.yml down -v
```

GitHub Actions (`.github/workflows/ci.yml`) runs the same checks plus dependency vulnerability scans.

## Back up saved reviews

```powershell
docker compose exec postgres sh -c 'pg_dump -U $POSTGRES_USER -d $POSTGRES_DB -Fc -t fact_records -t pipeline_runs -f /tmp/reviews.dump'
docker compose cp postgres:/tmp/reviews.dump reviews.dump
```

Restore with `docker compose cp reviews.dump postgres:/tmp/reviews.dump`, then `docker compose exec postgres sh -c 'pg_restore -U $POSTGRES_USER -d $POSTGRES_DB --clean --if-exists /tmp/reviews.dump'`. The decisions themselves are part of the code and reload at every start.

## Limitations

- No AI language model and no real embedding model are used.
- Fact checks are rules. They can miss a change in meaning or flag a harmless rewording.
- Question routing uses whole-word rules. A question naming two decisions is not limited to either, and a word used in another sense can pick the wrong workflow.
- Sign-in records a typed name with one shared access code. It does not prove who a reviewer is.
- There are no schema migrations. A version that changes table columns needs reviews exported, the volumes deleted, and the reviews restored.
