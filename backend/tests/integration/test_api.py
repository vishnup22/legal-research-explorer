"""Every workspace, through the HTTP API, against live PostgreSQL, Qdrant, and Neo4j."""

import os
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.auth import COOKIE, sign_in_limiter
from app.corpus.mock import MOCK_DOCUMENTS
from tests.integration.conftest import REVIEWER, sign_in

METHODS = ["postgres_fts", "postgres_pgvector", "qdrant_dense", "hybrid", "hybrid_graph"]


def ok(response: Any) -> dict[str, Any]:
    assert response.status_code == 200, response.text
    return dict(response.json())


def run_pipeline(client: TestClient, question: str) -> dict[str, Any]:
    return ok(client.post("/api/pipeline/run", json={"question": question}))


def stage_ids(run: dict[str, Any]) -> list[str]:
    return [stage["stage_id"] for stage in run["stages"]]


def stage(run: dict[str, Any], stage_id: str) -> dict[str, Any]:
    return next(item for item in run["stages"] if item["stage_id"] == stage_id)


def review(client: TestClient, item_id: str, approval: str = "approved", **extra: str) -> Any:
    return client.post("/api/facts/review", json={"item_id": item_id, "approval": approval, **extra})


def conclusions(record: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {item["id"]: item for item in record["conclusions"]}


@pytest.fixture
def approved_facts(client: TestClient) -> dict[str, Any]:
    record = ok(client.post("/api/facts/new-review"))["record"]
    for item in record["items"]:
        record = ok(review(client, item["id"]))["record"]
    return record


# Decisions


def test_documents_and_details(client: TestClient) -> None:
    documents = ok(client.get("/api/documents"))["documents"]
    assert len(documents) == 8
    for document in documents:
        detail = ok(client.get(f"/api/documents/{document['id']}"))
        assert len(detail["bundle"]["paragraphs"]) == len(detail["bundle"]["chunks"]) == 5
    assert client.get("/api/documents/missing").status_code == 404


# Case Connections


def test_tables_embeddings_and_projection(client: TestClient) -> None:
    for table in ("documents", "paragraphs", "chunks", "citations", "document_metadata"):
        assert ok(client.get(f"/api/database/tables/{table}"))["rows"]
    assert client.get("/api/database/tables/pg_user").status_code == 400

    detail = ok(client.get("/api/database/embeddings/mock-harquinda-c2"))
    stored = [float(value) for value in detail["postgres_pgvector"]["embedding"][1:-1].split(",")]
    assert detail["qdrant"]["vector"] == pytest.approx(stored, abs=1e-5)
    assert len(ok(client.get("/api/database/projection"))["points"]) == 40


def test_graph_has_every_citation_between_decisions(client: TestClient) -> None:
    graph = ok(client.get("/api/database/graph"))["graph"]
    actual = {
        (edge["source"], edge["target"])
        for edge in graph["edges"]
        if edge["relation"] == "CITES_DECISION"
    }
    by_docket = {document.docket: document.id for document in MOCK_DOCUMENTS}
    expected = {
        (f"decision:{document.id}", f"decision:{by_docket[citation.to_citation]}")
        for document in MOCK_DOCUMENTS
        for citation in document.citations
        if citation.to_citation in by_docket
    }
    assert len(expected) == 5
    assert actual == expected


# Compare Searches


def compare(client: TestClient, **body: Any) -> dict[str, list[dict[str, Any]]]:
    result = ok(client.post("/api/search/compare", json=body))
    assert [method["method"] for method in result["methods"]] == METHODS
    return {method["method"]: method["hits"] for method in result["methods"]}


@pytest.mark.parametrize("top_k", [1, 3, 5, 10])
def test_every_method_respects_the_same_limit(client: TestClient, top_k: int) -> None:
    hits = compare(client, query="unequal discussions with offerors", top_k=top_k)
    for method, rows in hits.items():
        assert 0 < len(rows) <= top_k, method
        assert len({row["chunk_id"] for row in rows}) == len(rows)
        assert [row["rank"] for row in rows] == list(range(1, len(rows) + 1))
    assert len(hits["hybrid_graph"]) == len(hits["hybrid"])


@pytest.mark.parametrize("query", ["prejudice", "small business set-aside", "key personnel"])
def test_vector_methods_return_only_similar_passages_and_agree(
    client: TestClient, query: str
) -> None:
    """Regression: passages with zero similarity were returned, and pgvector and Qdrant broke
    the tie differently, so unrelated passages were marked unique to one of them."""
    hits = compare(client, query=query, top_k=10)
    pgvector, qdrant = hits["postgres_pgvector"], hits["qdrant_dense"]
    assert pgvector and all(hit["score"] > 0 for hit in pgvector + qdrant)
    assert [hit["chunk_id"] for hit in pgvector] == [hit["chunk_id"] for hit in qdrant]
    assert not any(hit["unique_to_method"] for hit in pgvector + qdrant)


def test_graph_follows_a_citation_to_the_cited_point(client: TestClient) -> None:
    hits = compare(client, query="unequal discussions with offerors")["hybrid_graph"]
    cited = [hit for hit in hits if (hit["graph_reason"] or "").startswith("Cited by MOCK-105")]
    assert [hit["document_id"] for hit in cited] == ["mock-cindralux"]


def test_filters_apply_to_every_method_including_graph(client: TestClient) -> None:
    for filters in (
        {"outcome": "denied"},
        {"agency": "Mock Maritime Agency"},
        {"document_id": "mock-brennivar"},
    ):
        for method, rows in compare(client, query="discussions evaluation record", **filters).items():
            for row in rows:
                actual = {**row["metadata"], "document_id": row["document_id"]}
                assert filters.items() <= actual.items(), (method, filters)


# Ask a Question


def test_grounded_workflow(client: TestClient) -> None:
    run = run_pipeline(client, "What factors make discussions unequal?")
    assert run["workflow"] == "grounded_answer"
    assert stage_ids(run) == [
        "routing", "embedding", "retrieval", "graph", "context", "inference", "verification", "review",
    ]  # fmt: skip
    assert run["verification"]["all_citations_in_context"] is True
    assert run["citations"]


def test_comparison_workflow_runs_all_methods(client: TestClient) -> None:
    run = run_pipeline(client, "Compare full-text search and vector search for unequal discussions")
    assert run["workflow"] == "search_comparison"
    assert stage_ids(run) == [
        "routing", "embedding", "comparison", "overlap", "verification", "review",
    ]  # fmt: skip
    comparison = stage(run, "comparison")
    assert comparison["inputs"]["topic"] == "unequal discussions"
    assert [item["method"] for item in comparison["outputs"]["methods"]] == METHODS
    assert run["verification"]["all_citations_in_results"] is True


def test_fact_workflow_uses_only_approved_facts(client: TestClient) -> None:
    ok(client.post("/api/facts/new-review"))
    question = "Which parties requested relief?"
    run = run_pipeline(client, question)
    assert run["workflow"] == "fact_constrained_review"
    assert stage_ids(run) == [
        "routing", "fact_record", "fact_selection", "analysis", "verification", "review",
    ]  # fmt: skip
    assert "No answer yet" in run["answer"]
    assert run["citations"] == []
    # Regression: the checks passed with nothing to check, and did not say so.
    assert run["verification"]["facts_used"] == 0

    ok(review(client, "F-relief"))
    run = run_pipeline(client, question)
    assert run["verification"]["facts_used"] == 1
    assert stage(run, "fact_selection")["outputs"]["used"] == ["Relief requested"]
    assert "Harquinda requests that the Maritime Agency accept its proposal" in run["answer"]
    assert "Tarquell" not in run["answer"]


def test_fact_workflow_withholds_a_contradicted_fact(
    client: TestClient, approved_facts: dict[str, Any]
) -> None:
    run = run_pipeline(client, "What do the approved facts support?")
    assert "The Maritime Agency can defend rejection" in run["answer"]
    changed = "The agency server recorded receipt at 1:50 p.m."
    ok(review(client, "F-agency-clock", statement=changed))
    run = run_pipeline(client, "What do the approved facts support?")
    assert "Time received" in stage(run, "fact_selection")["outputs"]["withheld"]
    assert changed not in run["answer"]
    assert "The Maritime Agency can defend rejection" not in run["answer"]


# Fact Review


def test_approving_the_original_facts_supports_conclusions(approved_facts: dict[str, Any]) -> None:
    supported = {key: item["supported"] for key, item in conclusions(approved_facts).items()}
    assert supported == {
        "C-timely-if-agency-delay": True,
        "C-prejudice": True,
        "C-clock-controls": True,
        "C-unsupported-intent": False,
    }


def test_receipt_before_deadline_is_rejected_even_when_approved(
    client: TestClient, approved_facts: dict[str, Any]
) -> None:
    body = {"statement": "The agency server recorded receipt at 1:50 p.m."}
    record = ok(review(client, "F-agency-clock", **body))["record"]
    conclusion = conclusions(record)["C-clock-controls"]
    assert conclusion["supported"] is False
    assert "1:50 p.m. is not after the 2:00 p.m. deadline" in conclusion["invalidation_reason"]
    item = next(item for item in record["items"] if item["id"] == "F-agency-clock")
    assert item["approval"] == "approved" and item["validation_issues"]
    assert conclusions(record)["C-prejudice"]["supported"] is True


def test_freeze_requires_every_item_reviewed(client: TestClient) -> None:
    ok(client.post("/api/facts/new-review"))
    assert client.post("/api/facts/freeze").status_code == 400
    assert review(client, "F-missing").status_code == 404


def test_new_review_keeps_the_old_one(client: TestClient, approved_facts: dict[str, Any]) -> None:
    fresh = ok(client.post("/api/facts/new-review"))
    assert {item["approval"] for item in fresh["record"]["items"]} == {"pending"}
    newest = fresh["history"][0]
    assert (newest["kind"], newest["approved"], newest["reviewers"]) == ("closed", 13, [REVIEWER])
    saved = ok(client.get(f"/api/facts/history/{newest['id']}"))["record"]
    assert saved["items"] == approved_facts["items"]
    # Nothing was reviewed since, so there is nothing more to keep.
    assert ok(client.post("/api/facts/new-review"))["history"] == fresh["history"]
    assert client.get("/api/facts/history/harquinda-fact-review").status_code == 404


def test_approvals_at_the_same_moment_are_all_saved(client: TestClient) -> None:
    record = ok(client.post("/api/facts/new-review"))["record"]
    with ThreadPoolExecutor(13) as pool:
        for response in pool.map(lambda item: review(client, item["id"]), record["items"]):
            ok(response)
    items = ok(client.get("/api/facts"))["record"]["items"]
    assert [item["approval"] for item in items] == ["approved"] * 13
    assert {item["reviewed_by"] for item in items} == {REVIEWER}


def test_frozen_record_cannot_change_and_keeps_its_copy(
    client: TestClient, approved_facts: dict[str, Any]
) -> None:
    frozen = ok(client.post("/api/facts/freeze"))
    assert frozen["record"]["frozen_by"] == REVIEWER
    assert review(client, "F-relief", "rejected").status_code == 409
    assert client.post("/api/facts/freeze").status_code == 409

    ok(client.post("/api/facts/reopen"))
    changed = ok(review(client, "F-relief", "rejected"))["record"]
    assert changed["frozen"] is False
    copy_id = frozen["history"][0]["id"]
    assert ok(client.get(f"/api/facts/history/{copy_id}"))["record"] == frozen["record"]


def test_reopening_names_the_reviewer_and_keeps_the_frozen_copy(
    app: FastAPI, client: TestClient, approved_facts: dict[str, Any]
) -> None:
    """Regression: reopening a frozen record recorded neither who did it nor when."""
    # Reopening a record that is not frozen changes nothing and records nothing.
    assert ok(client.post("/api/facts/reopen"))["record"]["reopened_by"] is None

    frozen = ok(client.post("/api/facts/freeze"))
    other = TestClient(app)
    sign_in(other, "Second Reviewer")
    reopened = ok(other.post("/api/facts/reopen"))
    record = reopened["record"]
    assert (record["frozen"], record["frozen_by"]) == (False, None)
    assert record["reopened_by"] == "Second Reviewer"
    assert record["reopened_at"]
    assert ok(client.get("/api/facts"))["record"]["reopened_by"] == "Second Reviewer"

    # The history is unchanged, and its frozen copy still names who froze it.
    assert reopened["history"] == frozen["history"]
    copy = ok(client.get(f"/api/facts/history/{frozen['history'][0]['id']}"))["record"]
    assert (copy["frozen_by"], copy["reopened_by"]) == (REVIEWER, None)

    # Freezing again keeps the reopening in the new permanent copy.
    refrozen = ok(client.post("/api/facts/freeze"))
    newest = ok(client.get(f"/api/facts/history/{refrozen['history'][0]['id']}"))["record"]
    assert newest["reopened_by"] == "Second Reviewer"


@pytest.mark.parametrize("statement", ["", "   ", "??", "\x00\x00"])
def test_blank_wording_is_refused_not_ignored(client: TestClient, statement: str) -> None:
    ok(client.post("/api/facts/new-review"))
    response = review(client, "F-relief", statement=statement)
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)
    items = ok(client.get("/api/facts"))["record"]["items"]
    assert {item["approval"] for item in items} == {"pending"}


# Search Accuracy


def test_benchmark_can_tell_graph_search_from_hybrid(client: TestClient) -> None:
    report = ok(client.post("/api/benchmarks/run"))
    assert [method["method"] for method in report["methods"]] == METHODS
    by_method = {method["method"]: method for method in report["methods"]}
    for method in report["methods"]:
        assert len(method["per_query"]) == 10
        assert all(len(row["retrieved"]) <= 5 for row in method["per_query"])
        for metric in method["metrics"]:
            if metric["unit"] == "":
                assert 0 <= metric["value"] <= 1

    # One process serves every method, so memory is one number, the same for each.
    memory = {
        metric["value"]
        for method in report["methods"]
        for metric in method["metrics"]
        if metric["name"] == "memory_mb"
    }
    assert len(memory) == 1
    # Precision is out of 5 even when a method returns fewer.
    for method in report["methods"]:
        precision = next(m["value"] for m in method["metrics"] if m["name"] == "precision@k")
        rows = method["per_query"]
        assert precision == round(sum(row["precision"] for row in rows) / len(rows), 4)
        assert all(row["precision"] * 5 == pytest.approx(round(row["precision"] * 5)) for row in rows)

    # The comparison must be able to change. It is not asserted that graph search wins.
    graph_rows = by_method["hybrid_graph"]["per_query"]
    assert any(row["added_by_graph"] for row in graph_rows)
    assert [row["retrieved"] for row in graph_rows] != [
        row["retrieved"] for row in by_method["hybrid"]["per_query"]
    ]
    assert any("cited-authority questions from" in note for note in report["notes"])


# The scores published in README.md. Searches are deterministic, so they must not drift. If the
# collection, the questions, or a search method changes, update README.md with the new numbers.
PUBLISHED_SCORES = {
    "postgres_fts": {"recall@k": 0.57, "precision@k": 0.32, "mrr": 0.61, "ndcg@k": 0.47},
    "postgres_pgvector": {"recall@k": 0.67, "precision@k": 0.38, "mrr": 0.88, "ndcg@k": 0.62},
    "qdrant_dense": {"recall@k": 0.67, "precision@k": 0.38, "mrr": 0.88, "ndcg@k": 0.62},
    "hybrid": {"recall@k": 0.60, "precision@k": 0.34, "mrr": 0.64, "ndcg@k": 0.51},
    "hybrid_graph": {"recall@k": 0.63, "precision@k": 0.36, "mrr": 0.67, "ndcg@k": 0.52},
}
PUBLISHED_RECALL_BY_KIND = {
    "postgres_fts": (0.80, 0.33),
    "postgres_pgvector": (0.87, 0.47),
    "qdrant_dense": (0.87, 0.47),
    "hybrid": (0.87, 0.33),
    "hybrid_graph": (0.73, 0.53),
}


def test_benchmark_matches_the_published_scores(client: TestClient) -> None:
    first = ok(client.post("/api/benchmarks/run"))
    second = ok(client.post("/api/benchmarks/run"))
    for report in (first, second):
        for method in report["methods"]:
            scores = {m["name"]: round(m["value"], 2) for m in method["metrics"]}
            expected = PUBLISHED_SCORES[method["method"]]
            assert {name: scores[name] for name in expected} == expected, method["method"]
            direct, cited = PUBLISHED_RECALL_BY_KIND[method["method"]]
            assert scores["recall@k (direct questions)"] == direct, method["method"]
            assert scores["recall@k (cited-authority questions)"] == cited, method["method"]
    # Same passages in the same order on every run; only the timings may differ.
    for a, b in zip(first["methods"], second["methods"], strict=True):
        assert [row["retrieved"] for row in a["per_query"]] == [row["retrieved"] for row in b["per_query"]]


# Questions that do not belong


@pytest.mark.parametrize(
    "question", ["What is the best pizza recipe?", "Who won the football match yesterday?", "xxxxxx", "中文法律"]
)
def test_unrelated_question_gets_no_answer(client: TestClient, question: str) -> None:
    run = run_pipeline(client, question)
    assert run["answer"].startswith("No answer.")
    assert run["citations"] == []
    result = ok(client.post("/api/search/compare", json={"query": question}))
    assert result["on_topic"] is False
    assert all(method["hits"] == [] for method in result["methods"])


@pytest.mark.parametrize("item", MOCK_DOCUMENTS, ids=lambda item: item.docket)
def test_every_topic_is_answered(client: TestClient, item: Any) -> None:
    for question in (*item.issues, f"What was decided about {item.title.split(' — ')[1]}?"):
        assert ok(client.post("/api/search/compare", json={"query": question}))["on_topic"], question
    run = run_pipeline(client, f"Which parties were involved in the {item.agency} protest?")
    if item.id == "mock-harquinda":
        assert run["workflow"] == "fact_constrained_review"
    else:
        assert item.awardee in run["answer"]
        assert run["citations"] == [item.citation]


@pytest.mark.parametrize("text", ["   ", "???", "\x00\x00\x00"])
def test_input_without_words_is_refused(client: TestClient, text: str) -> None:
    for path, body in (("/api/search/compare", {"query": text}), ("/api/pipeline/run", {"question": text})):
        response = client.post(path, json=body)
        assert response.status_code == 422
        assert "enter some words" in response.json()["detail"]


@pytest.mark.parametrize(
    ("path", "body", "detail"),
    [
        ("/api/search/compare", {"query": "late " * 101}, "Query: Use at most 500 characters, not 504."),
        ("/api/pipeline/run", {"question": "ab"}, "Question: Use at least 3 characters, not 2."),
        (
            "/api/facts/review",
            {"item_id": "F-relief", "approval": "approved", "statement": "word " * 401},
            "Statement: Use at most 2000 characters, not 2004.",
        ),
        ("/api/session", {"name": "Al " * 30}, "Name: Use at most 80 characters, not 89."),
    ],
)
def test_text_length_is_reported_in_characters(
    client: TestClient, path: str, body: dict[str, Any], detail: str
) -> None:
    """Regression: these said "Value should have at most 500 items after validation"."""
    response = client.post(path, json=body)
    assert response.status_code == 422
    assert response.json()["detail"] == detail


def test_hidden_control_characters_are_dropped(client: TestClient) -> None:
    assert run_pipeline(client, "late\x00 proposal")["question"] == "late proposal"


# Saved answers


def test_review_can_be_undone_and_names_the_reviewer(client: TestClient) -> None:
    run = run_pipeline(client, "When may a late proposal still be considered?")
    path = f"/api/pipeline/{run['run_id']}/review"
    reviewed = ok(client.post(path, json={"reviewed": True}))
    assert (reviewed["attorney_review_status"], reviewed["reviewed_by"]) == ("reviewed_by_attorney", REVIEWER)
    undone = ok(client.post(path, json={"reviewed": False}))
    assert (undone["attorney_review_status"], undone["reviewed_by"]) == ("awaiting_attorney_review", None)
    assert client.post("/api/pipeline/missing/review", json={"reviewed": True}).status_code == 404


def test_every_saved_answer_can_be_reached(client: TestClient) -> None:
    for _ in range(3):
        run_pipeline(client, "late proposal")
    first = ok(client.get("/api/pipeline?limit=2"))
    second = ok(client.get("/api/pipeline?limit=2&offset=2"))
    assert first["total"] >= 3
    assert not {run["run_id"] for run in first["runs"]} & {run["run_id"] for run in second["runs"]}


# Sign-in and health


def test_nothing_is_served_without_signing_in(app: FastAPI, client: TestClient) -> None:
    # Reuses the running application, so no second startup is needed.
    visitor = TestClient(app)
    assert visitor.get("/api/session").json()["name"] is None
    paths = app.openapi()["paths"]
    for path, methods in paths.items():
        if path in {"/api/session", "/api/health"}:
            continue
        for method in methods:
            assert visitor.request(method, path).status_code == 401, (method, path)
    wrong = {"name": "Visitor", "access_code": "wrong code"}
    assert visitor.post("/api/session", json=wrong).status_code == 403


def test_signing_out(app: FastAPI, client: TestClient) -> None:
    visitor = TestClient(app)
    sign_in(visitor, "Visitor")
    assert visitor.get("/api/session").json()["name"] == "Visitor"
    token = visitor.cookies[COOKIE]
    visitor.delete("/api/session")
    assert visitor.get("/api/documents").status_code == 401
    # Regression: a copy of the cookie kept working after sign-out.
    copied = TestClient(app, cookies={COOKIE: token})
    assert copied.get("/api/documents").status_code == 401
    assert copied.get("/api/session").json()["name"] is None
    # Other sessions are not affected.
    assert client.get("/api/documents").status_code == 200


def test_access_codes_sent_at_once_are_limited(app: FastAPI, client: TestClient) -> None:
    """Regression: wrong codes were only delayed, so parallel guesses were never limited."""
    guesser = TestClient(app, headers={"X-Real-IP": "203.0.113.7"})
    wrong = {"name": "Guesser", "access_code": "not the code"}
    with ThreadPoolExecutor(25) as pool:
        statuses = sorted(pool.map(lambda _: guesser.post("/api/session", json=wrong).status_code, range(25)))
    assert statuses == [403] * sign_in_limiter.limit + [429] * (25 - sign_in_limiter.limit)

    right = {"name": "Guesser", "access_code": os.environ["ACCESS_CODE"]}
    refused = guesser.post("/api/session", json=right)
    assert refused.status_code == 429
    assert "Too many incorrect access codes" in refused.json()["detail"]
    assert int(refused.headers["Retry-After"]) > 0
    # Another visitor can still sign in.
    sign_in(TestClient(app), "Visitor")


def test_stopped_database_is_reported_by_name(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.main import state

    assert client.get("/api/health").json()["status"] == "ok"

    def stopped(*_args: object, **_kwargs: object) -> None:
        # What the driver really raises when the Neo4j container is stopped.
        raise ValueError("Cannot resolve address neo4j:7687")

    monkeypatch.setattr(state.neo4j.driver, "verify_connectivity", stopped)
    monkeypatch.setattr(state.neo4j.driver, "session", stopped)
    health = client.get("/api/health")
    assert health.status_code == 503
    assert health.json()["databases"]["neo4j"] == "not responding"
    search = client.post("/api/search/compare", json={"query": "late proposal"})
    assert search.status_code == 503
    assert "Neo4j database is not responding" in search.json()["detail"]
