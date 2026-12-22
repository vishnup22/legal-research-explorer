# Five-minute presentation for attorneys

Every decision on screen is a mock decision. Say so at the start, and point to the banner.

**Before you begin:** set `CLIENT_NAME` in `.env` if the sign-in page should name the client (see README), start the application, sign in, open **Fact Review**, and click **Start a new review**. Saved reviews survive restarts, so this is how to return every fact to pending. A copy of the earlier review is kept.

## Minute 1: The decision

Open **Decisions** and select Harquinda Systems.

Say: "Before any software, there is a decision. We can read its paragraphs, see the parties, and follow what it cites."

## Minute 2: How decisions connect

Open **Case Connections**.

Say: "An arrow means one decision cites another. A dashed line means they address the same issue."

Select Brennivar Medical to see its parties, issues, and rules, then follow a link to another decision. Open **Tables** to show the same decisions as rows. Open **Similarity map** and click a point to read the passage behind it.

## Minute 3: One question, five searches

Open **Compare Searches** and run `unequal discussions with offerors`.

Say: "Full-text search looks for matching words. Vector search looks for similar wording. Hybrid search combines both. Graph search gives two of the five places to passages from decisions that are cited or share an issue."

Select a passage marked **graph link** to show why it was added. Do not declare a winner from 8 mock decisions.

## Minute 4: From question to attorney review

Open **Ask a Question** and run the late proposal question.

Say: "No AI model wrote this. It copies the passages it found, each with its decision and paragraph. The two Brennivar passages are marked: the knowledge graph added one because Harquinda cites Brennivar, and the other because the two decisions share an issue. Every step can be opened. Then the work stops and waits for an attorney." Open one or two steps, then click **Mark as reviewed** to show the reviewer's name.

Run `Which parties requested relief?`. This answer comes only from approved facts, so it offers nothing until an attorney approves them.

## Minute 5: Facts first, then analysis

Open **Fact Review**.

Say: "The software keeps claims, disputed points, and established facts apart. No conclusion is offered until the attorney approves the facts under it. The checks on the wording are fixed rules, not an AI model."

1. Approve every fact. Three conclusions become supported.
2. Click **Freeze the record**. Facts can no longer change, and a permanent copy appears under Saved reviews.
3. Click **Reopen for changes**. Change Time received to `1:50 p.m.` and click **Approve**. The mismatch with the decision is shown, and the conclusions that need a late receipt are withheld even though the fact is approved.

If time remains, open **Search Accuracy** and click **Measure accuracy**. Say: "On these ten questions, similarity search alone scores best overall, and hybrid search does not beat it. The knowledge graph raises recall on questions that need a cited decision, from 0.33 to 0.53, and lowers it on direct questions, from 0.87 to 0.73. Those questions were written to test the graph, and ten questions on invented decisions do not predict results on real ones."
