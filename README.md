# Legal Research Explorer

> **Every case, company, agency, and rule in this application is invented.** Nothing here is legal authority, and nothing may be cited. The application says so on every screen.

## 1. Project overview

Legal Research Explorer is a working demonstration of what happens inside modern legal research software. It shows how decisions are stored, how different search methods find passages, how citations between decisions can be followed, and how a draft answer can be held back until an attorney has checked the facts behind it.

It uses a small collection of **8 invented bid protest decisions** (40 paragraphs in all). The collection is small enough that every result can be checked by hand, so nothing on screen has to be taken on trust.

**Why it was built.** Research tools increasingly describe themselves with terms like "vector search", "knowledge graph", and "AI-generated answers". This project lets attorneys and other non-technical readers see what those terms mean in practice, where each technique helps, where it falls short, and where attorney judgment must remain in control.

## 2. Legal research challenges it explores

| Challenge | What the application shows |
| --- | --- |
| **Finding the relevant decisions.** The right passage may not use the words in the question. | Five search methods side by side on the same question, so their differences are visible. |
| **Tracing citations.** A holding often depends on a decision it cites. | A citation map between decisions, with the point each decision is cited for. |
| **Choosing a retrieval approach.** Each method has strengths and blind spots. | Measured accuracy of all five methods on 10 questions with known answers. |
| **Validating evidence before conclusions.** An approved fact can be reworded until it no longer matches the record. | Conclusions appear only when the attorney-approved facts under them still match the cited paragraph. |

## 3. How it works

From a legal question to attorney review, every step is recorded and can be opened afterwards.

```mermaid
flowchart LR
    Q["Attorney asks<br/>a question"] --> R{"Which kind<br/>of question?"}
    R -->|"About a topic or decision"| S["Search the passages"]
    R -->|"Compares search methods"| C["Run all five searches<br/>side by side"]
    R -->|"About facts, parties, relief"| F["Read the attorney-approved<br/>fact record"]
    S --> G["Follow citations and<br/>shared issues"]
    G --> D["Draft from the selected<br/>passages, each cited"]
    F --> D2["Draft from approved facts,<br/>withholding unsupported conclusions"]
    C --> D3["Summarize what each<br/>method found"]
    D --> V["Check every citation<br/>against its sources"]
    D2 --> V
    D3 --> V
    V --> A["Stop for attorney review"]
```

1. **The question is sorted** into one of three workflows by fixed word rules. A question that names a decision (by docket, party, or agency) is limited to that decision.
2. **Evidence is gathered.** Passages are found by search and by following citations, or facts are read from the attorney-approved record.
3. **A draft is assembled.** No AI model writes it. A template copies the selected passages word for word, each with its decision and paragraph number.
4. **Citations are checked.** The software confirms that every decision named in the draft is among the passages it used.
5. **The work stops for attorney review.** Nothing is filed or sent. An attorney can mark the answer as reviewed, which records their name and the time, and can undo that.

## 4. Key capabilities: the six workspaces

### Decisions: read the cases

Read each mock decision as you would read any case: the parties, the agency, the outcome, the numbered paragraphs, and what it cites. Citations to other decisions in the collection are links.

*Scenario:* open Harquinda Systems (MOCK-106), a late-proposal protest. Paragraph 2 records a transmission at 1:58 p.m. and a receipt at 2:04 p.m. against a 2:00 p.m. deadline. The decision cites Brennivar Medical (MOCK-105) on competitive prejudice, and one click opens it.

![Decisions workspace showing the Harquinda Systems decision](docs/images/decisions.png)

### Case Connections: see how decisions relate

A map of which decision cites which (solid arrows) and which decisions address the same issue (dashed lines). The collection has 5 citations between decisions. Two further views show the same decisions as database tables and as a "similarity map", where passages with similar wording sit close together.

*Scenario:* select Brennivar Medical to see its parties, issues, and rules, which decision it cites (Cindralux Cyber), and which decisions cite it (Harquinda Systems and Marrowyn Analytics).

![Case Connections workspace showing the citation map](docs/images/case-connections.png)

### Compare Searches: one question, five search methods

Type one question and see, side by side, which passages each of the five search methods finds and in what order. Passages only one method found are marked "unique". Passages added by following citations are marked "graph link", with the reason. Results can be filtered by agency and outcome.

*Scenario:* for "unequal discussions with offerors", all five methods rank the same Brennivar paragraph first. Only the knowledge-graph method brings in Cindralux Cyber ¶ 4, because Brennivar cites Cindralux on documenting technical judgments.

![Compare Searches workspace with five methods side by side](docs/images/compare-searches.png)

### Ask a Question: a cited draft, step by step

Ask a question in plain English. The application chooses a workflow, gathers evidence, assembles a draft in which every point carries its citation and paragraph, checks those citations, and stops for review. Each step shows what went in and what came out. Every answer is saved and can be reopened later.

*Scenario:* "When may a late proposal still be considered?" returns three Harquinda paragraphs and two Brennivar paragraphs. The Brennivar passages are labeled as added through the knowledge graph: one because Harquinda cites Brennivar on prejudice, the other because the two decisions share an issue.

*Scenario:* "Which parties requested relief?" is answered only from approved facts. Before an attorney approves any, the answer is "No answer yet."

![Ask a Question workspace with a cited draft answer](docs/images/ask-a-question.png)

### Fact Review: approve facts before analysis

The 13 facts of the Harquinda decision are sorted into parties, requested relief, established facts, asserted facts, disputed facts, supporting evidence, legal claims, arguments, and counterarguments. Each one shows the paragraph it comes from. An attorney approves, rejects, or rewords each fact. Four possible conclusions are listed beside them and are offered only when the facts they depend on support them.

*Scenario:* approve all 13 facts and three conclusions become supported. The fourth, "The contracting officer intended to exclude Harquinda", is never supported because no fact in the record says so. Now reword "Time received" to 1:50 p.m. and approve it. The application flags that the time no longer matches the decision, and withholds the two conclusions that depend on a late receipt.

The record can be **frozen**, which locks it and keeps a permanent copy. It can be **reopened**, which records who reopened it and when. A **new review** keeps a copy of the previous one.

![Fact Review workspace showing a reworded fact flagged and conclusions withheld](docs/images/fact-review.png)

### Search Accuracy: which method finds more

Runs 10 test questions, each with known correct passages, through all five methods and reports how much each found. The results are discussed in section 6.

![Search Accuracy workspace with the score table](docs/images/search-accuracy.png)

## 5. System architecture

```mermaid
flowchart TB
    U[Browser] --> W["Web application (React)<br/>the screens you use"]
    W --> API["Application server (FastAPI)<br/>runs searches, workflows, and checks"]
    API --> PG[("PostgreSQL + pgvector<br/>decisions, word search,<br/>similarity search, saved reviews")]
    API --> QD[("Qdrant<br/>specialized similarity search")]
    API --> NJ[("Neo4j<br/>knowledge graph of citations,<br/>parties, and issues")]
```

| Component | What it does here | Why this technology |
| --- | --- | --- |
| **React** | The screens: the six workspaces | A standard way to build interactive web pages |
| **FastAPI** | Receives requests, runs the searches and workflows, applies the fact checks | A Python web framework that checks the form of every request before acting on it |
| **PostgreSQL** | Stores the decisions, paragraphs, and citations, plus every saved answer and review. Also does word-based (full-text) search | A mature, widely used open-source database |
| **pgvector** | Adds similarity search to PostgreSQL | Shows similarity search inside an ordinary database, without a separate system |
| **Qdrant** | Similarity search over the same data | A database built only for similarity search, to compare with pgvector on equal terms |
| **Neo4j** | Stores the knowledge graph: decisions, parties, issues, rules, and who cites whom | Built for following relationships, such as "decisions cited by the decisions I found" |

Everything runs on one computer in Docker containers, and nothing is sent to an outside service. `ARCHITECTURE.md` has the technical detail.

## 6. Search method comparison

### The five methods in plain English

| Method | How it finds passages | Good at | Weak at |
| --- | --- | --- | --- |
| **Full-text** | Looks for passages containing the words in the question | Precise terms of art, such as "unequal discussions" | Passages that say the same thing in other words |
| **pgvector** | Turns text into a list of numbers and finds passages whose numbers are closest | Related wording | Can return passages that merely sound similar |
| **Qdrant** | The same similarity search, in a dedicated database | Same as pgvector. Designed only for this kind of search | Same as pgvector |
| **Hybrid** | Combines the full-text and pgvector rankings | Balancing exact words and similar wording | Can rank below either method alone |
| **Hybrid + graph** | Keeps the top 3 hybrid results and gives up to 2 of 5 places to passages from decisions the top results cite or share an issue with | Bringing in the cited authority behind a holding | Can push out a directly relevant passage |

All five search the same 40 passages, with the same filters, and return at most the same number of results, so the comparison is fair.

### Verified results

Ten test questions, 5 results each:
- **5 direct questions**, where the answer is in one decision.
- **5 cited-authority questions**, which also need a passage from a decision that the first one cites.

| Measure (0 to 1, higher is better) | Full-text | pgvector | Qdrant | Hybrid | Hybrid + graph |
| --- | --- | --- | --- | --- | --- |
| Recall, all 10 questions | 0.57 | 0.67 | 0.67 | 0.60 | 0.63 |
| Recall, 5 direct questions | 0.80 | 0.87 | 0.87 | 0.87 | 0.73 |
| Recall, 5 cited-authority questions | 0.33 | 0.47 | 0.47 | 0.33 | 0.53 |
| Precision (relevant results out of 5) | 0.32 | 0.38 | 0.38 | 0.34 | 0.36 |
| Mean reciprocal rank | 0.61 | 0.88 | 0.88 | 0.64 | 0.67 |
| nDCG | 0.47 | 0.62 | 0.62 | 0.51 | 0.52 |

What the measures mean:
- **Recall:** how many of the correct passages were found.
- **Precision:** how many of the 5 results were correct.
- **Mean reciprocal rank:** how near the top the first correct passage appears.
- **nDCG:** how well the most important passages are placed first.

The searches give the same results every time, and an automated test checks that these numbers do not change.

### Trade-offs

- **Similarity search alone (pgvector or Qdrant) scored best on most measures** in this collection. Combining it with word search (hybrid) did not improve on it.
- **pgvector and Qdrant scored identically**, because they hold the same data and return the same passages. Choosing between them is about operations and scale, not accuracy.
- **The knowledge graph is a trade-off.** It raised recall on cited-authority questions from 0.33 to 0.53, and lowered it on direct questions from 0.87 to 0.73, because the places it fills push out other passages. The cited-authority questions were written to test the graph, so they show that its links work, not how often attorneys need them.
- **Speed.** Every method returned results in well under a tenth of a second. The graph method is the slowest because it makes additional database queries.
- **Scale.** Ten questions on 40 invented passages cannot predict results on real decisions. These numbers illustrate the trade-offs; they do not rank the products.

## 7. Evidence validation and attorney review

**Citation traceability.** Every point in a draft answer names its decision and paragraph (for example, "MOCK-106, Harquinda Systems (mock), ¶ 4"). Passages brought in through a citation are labeled with the reason. Before the work stops for review, the software confirms that every decision cited in the draft is among the passages it used.

**Fact approval.** Facts are kept in separate categories, so an allegation or a disputed point is never presented as an established fact. No fact is used until an attorney approves it, and each approval records the reviewer's name and the time.

**Withholding unsupported conclusions.** Approval alone is not enough. When a fact is reworded, its wording is compared with the paragraph it cites, and the application flags changed:
- times, dates, and numbers;
- names, and words that do not appear in the cited paragraph;
- negatives (such as an added "not");
- qualifiers (such as dropping "asserts" or "disputed");
- word order.

It also checks that the facts still say what each conclusion assumes, for example that receipt came after the deadline. A conclusion with a flagged or unapproved fact is withheld, and the reason is stated.

**A permanent record.** Frozen reviews, earlier reviews, and every saved answer are kept in the database and survive restarts.

## 8. Current scope and limitations

| Part | Status |
| --- | --- |
| The 8 decisions, their parties, agencies, rules, and citations | **Synthetic.** Written for this demonstration |
| Full-text search, pgvector, Qdrant, and Neo4j queries | **Real.** Every search and citation walk is a live database query |
| Saved answers, fact reviews, frozen copies, reviewer names and times | **Real.** Stored in PostgreSQL |
| The numbers used for similarity search | **Simulated.** A fixed word-based rule stands in for an AI embedding model. It does not understand meaning |
| Draft answers | **Simulated.** A template copies stored passages or approved facts. No AI language model is used |
| Choosing a workflow for a question | **Rule-based.** Whole-word patterns, not an understanding of the question |
| Fact checks | **Rule-based.** They can miss a change in meaning and can flag a harmless rewording |

Further limitations:

- **Fact Review covers one decision** (Harquinda Systems).
- **Question routing is literal.** A question that names two decisions is not limited to either. A decision described only by topic ("the key personnel case") is recognized only in questions about facts, parties, or relief. A word used in another sense can pick the wrong workflow; for example, "which" together with "search" starts a search comparison.
- **Sign-in is not identity verification.** The name typed at sign-in is recorded as given. There is one shared access code and no individual passwords or permissions.
- **No upgrades in place.** A future version that changes how data is stored would require exporting saved reviews and loading them again.

## 9. Getting started

This section is for whoever installs and maintains the application.

### Requirements

- [Docker Desktop](https://www.docker.com/products/docker-desktop/), with about 2 GB of free memory (the running application uses about 1.2 GB).
- Free ports on this computer: 8080, 8000, 55432, 6333, 6334, 7474, 7687.
- Node.js 22, only for running the browser tests.

### Install and start

```powershell
git clone https://github.com/vishnup22/legal-research-explorer.git
cd legal-research-explorer
docker compose up -d --build --wait
```

Open **http://localhost:8080** and sign in with your name. The first start downloads the databases and builds the application, which takes several minutes. Later starts take under a minute.

### Configuration (optional)

Copy `.env.example` to `.env`, change what you need, and run the start command again.

| Setting | Effect |
| --- | --- |
| `CLIENT_NAME` | Shows "Prepared for ..." on the sign-in page and in the sidebar |
| `ACCESS_CODE` | Requires a code at sign-in (at least 8 characters). After 10 wrong codes in 15 minutes, that computer must wait before trying again |
| `BIND_ADDRESS=0.0.0.0` | Lets other computers connect. Requires `ACCESS_CODE`. Put an HTTPS proxy in front on any network you do not control |
| Database passwords | Set them before the first start. The databases read them only when they are first created |

The database ports always accept connections from this computer only.

### Testing

The tests run on a separate copy of the application with its own data, so they never touch saved reviews.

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
# Keep both -f options. Without them, -v deletes the application's saved reviews.
docker compose -f docker-compose.yml -f docker-compose.test.yml down -v
```

The suite covers every workspace through the browser, every API path against the live databases, persistence across restarts, and the benchmark numbers above. GitHub Actions (`.github/workflows/ci.yml`) runs the same checks plus scans for known vulnerabilities in dependencies.

### Maintenance

| Task | How |
| --- | --- |
| Check health | Open http://localhost:8080/api/health. Each database should report "ok" |
| Stop | `docker compose down` keeps all saved reviews and answers |
| Update to a new version | `git pull`, then `docker compose up -d --build --wait` |
| Reset everything | `docker compose down -v`. **This deletes all saved reviews and answers** |

Back up saved reviews:

```powershell
docker compose exec postgres sh -c 'pg_dump -U $POSTGRES_USER -d $POSTGRES_DB -Fc -t fact_records -t pipeline_runs -f /tmp/reviews.dump'
docker compose cp postgres:/tmp/reviews.dump reviews.dump
```

Restore them (this replaces the reviews saved now):

```powershell
docker compose cp reviews.dump postgres:/tmp/reviews.dump
docker compose exec postgres sh -c 'pg_restore -U $POSTGRES_USER -d $POSTGRES_DB --clean --if-exists /tmp/reviews.dump'
```

The decisions need no backup. They are part of the code and are reloaded at every start.

### Further reading

- `PRESENTATION.md`: a five-minute walkthrough for presenting to attorneys.
- `ARCHITECTURE.md`: technical design, data model, and API.
