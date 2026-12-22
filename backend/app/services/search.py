from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.embeddings.mock import CONCEPTS, MockEmbeddingProvider
from app.models import ComparisonResponse, MethodResult, SearchFilters, SearchHit, SearchMethod
from app.services.resources import Timer
from app.stores.neo4j_store import Neo4jStore
from app.stores.postgres import PostgresStore
from app.stores.qdrant_store import QdrantStore

METHOD_LABELS: dict[SearchMethod, tuple[str, str]] = {
    "postgres_fts": (
        "PostgreSQL full-text search",
        "Finds passages that contain the words in the question, using an ordinary PostgreSQL word index.",
    ),
    "postgres_pgvector": (
        "PostgreSQL with pgvector",
        "Turns the question into numbers and finds the passages with the closest numbers, inside PostgreSQL.",
    ),
    "qdrant_dense": (
        "Qdrant dense search",
        "Does the same in Qdrant, a database built for this kind of search, with the same numbers, passages, and filters.",
    ),
    "hybrid": (
        "Hybrid retrieval",
        "Combines the full-text and pgvector rankings, so a passage can appear for its words or for its similarity.",
    ),
    "hybrid_graph": (
        "Hybrid retrieval with knowledge graph",
        "Keeps the best hybrid results and gives up to 2 of 5 places to passages reached through the knowledge graph: first decisions that the top results cite, then decisions that share an issue.",
    ),
}


def _hits_from_rows(
    rows: list[dict[str, Any]], method: SearchMethod, graph_reason: str | None = None
) -> list[SearchHit]:
    hits: list[SearchHit] = []
    for index, row in enumerate(rows, start=1):
        hits.append(
            SearchHit(
                rank=index,
                chunk_id=str(row["chunk_id"]),
                document_id=str(row["document_id"]),
                citation=str(row["citation"]),
                title=str(row["title"]),
                passage=str(row["passage"]),
                score=round(float(row.get("score") or 0.0), 6),
                method=method,
                graph_reason=graph_reason or row.get("graph_reason"),
                metadata={
                    "agency": str(row.get("agency") or ""),
                    "outcome": str(row.get("outcome") or ""),
                },
            )
        )
    return hits


def reciprocal_rank_fusion(
    ranked_lists: list[list[dict[str, Any]]], top_k: int, k: int = 60
) -> list[dict[str, Any]]:
    scores: dict[str, float] = defaultdict(float)
    payload: dict[str, dict[str, Any]] = {}
    for ranked in ranked_lists:
        for rank, row in enumerate(ranked, start=1):
            chunk_id = str(row["chunk_id"])
            scores[chunk_id] += 1.0 / (k + rank)
            payload[chunk_id] = row
    ordered = sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:top_k]
    fused: list[dict[str, Any]] = []
    for chunk_id, score in ordered:
        row = dict(payload[chunk_id])
        row["score"] = score
        fused.append(row)
    return fused


def graph_slots(top_k: int) -> int:
    """Places in the result list reserved for graph passages (2 of 5)."""
    return top_k * 2 // 5


def rank_graph_links(links: list[dict[str, Any]], seed_ids: list[str]) -> list[dict[str, Any]]:
    """Order links by relationship strength and by how highly the starting decision ranked."""
    weight = {"cites": 1.0, "shares_issue": 0.5}
    position = {seed_id: index for index, seed_id in enumerate(seed_ids, start=1)}
    scored = [
        {**link, "score": weight[str(link["relation"])] / position[str(link["seed_id"])]}
        for link in links
    ]
    return sorted(
        scored,
        key=lambda link: (
            -float(link["score"]),
            str(link["relation"]),
            str(link["related_id"]),
            str(link["detail"]),
        ),
    )


# A question must share at least this much of its wording with the collection to be searched.
ON_TOPIC_SHARE = 0.5
_CONCEPT_WORDS = " ".join(phrase for _, phrases in CONCEPTS for phrase in phrases)


class SearchService:
    def __init__(
        self,
        postgres: PostgresStore,
        qdrant: QdrantStore,
        neo4j: Neo4jStore,
        embedder: MockEmbeddingProvider,
    ) -> None:
        self.postgres = postgres
        self.qdrant = qdrant
        self.neo4j = neo4j
        self.embedder = embedder

    def on_topic(self, query: str) -> bool:
        """Similarity search always returns something, so first check there is something to find."""
        return self.postgres.known_word_share(query, _CONCEPT_WORDS) >= ON_TOPIC_SHARE

    def _hybrid_rows(
        self, query: str, query_vector: list[float], filters: SearchFilters, top_k: int
    ) -> list[dict[str, Any]]:
        candidates = max(top_k * 3, 10)
        fts_rows = self.postgres.search_fts(query, filters, candidates)
        vector_rows = self.postgres.search_vector(query_vector, filters, candidates)
        return reciprocal_rank_fusion([fts_rows, vector_rows], top_k)

    def _with_graph_passages(
        self,
        hybrid_rows: list[dict[str, Any]],
        query_vector: list[float],
        filters: SearchFilters,
        top_k: int,
    ) -> list[dict[str, Any]]:
        """Swap the weakest hybrid hits for graph passages without lengthening the list."""
        slots = graph_slots(top_k)
        head = hybrid_rows[: top_k - slots]
        seed_ids = list(dict.fromkeys(str(row["document_id"]) for row in head))
        chosen = {str(row["chunk_id"]) for row in head}
        already_found = {str(row["chunk_id"]) for row in hybrid_rows}
        added: list[dict[str, Any]] = []
        for link in rank_graph_links(self.neo4j.related_decisions(seed_ids), seed_ids):
            if len(added) == slots:
                break
            related_id = str(link["related_id"])
            if filters.document_id not in (None, related_id):
                continue
            cites = link["relation"] == "cites"
            # A citation says what it is cited for, so look for that point in the cited decision.
            probe = self.embedder.embed(str(link["detail"])) if cites else query_vector
            scope = filters.model_copy(update={"document_id": related_id})
            for row in self.postgres.search_vector(probe, scope, 1):
                if str(row["chunk_id"]) in chosen:
                    continue
                chosen.add(str(row["chunk_id"]))
                row["score"] = link["score"]
                row["graph_reason"] = (
                    f"Cited by {link['seed_docket']}. {link['detail']}"
                    if cites
                    else f"Shares an issue with {link['seed_docket']}: {link['detail']}."
                )
                if str(row["chunk_id"]) in already_found:
                    row["graph_reason"] += " Hybrid search had also found this passage."
                added.append(row)
        spare = [row for row in hybrid_rows if str(row["chunk_id"]) not in chosen]
        return (head + added + spare)[:top_k]

    def run_method(
        self,
        method: SearchMethod,
        query: str,
        filters: SearchFilters,
        top_k: int,
    ) -> MethodResult:
        timer = Timer()
        query_vector = self.embedder.embed(query)
        if method == "postgres_fts":
            rows = self.postgres.search_fts(query, filters, top_k)
            hits = _hits_from_rows(rows, method)
        elif method == "postgres_pgvector":
            rows = self.postgres.search_vector(query_vector, filters, top_k)
            hits = _hits_from_rows(rows, method)
        elif method == "qdrant_dense":
            rows = self.qdrant.search(query_vector, filters, top_k)
            hits = _hits_from_rows(rows, method)
        elif method == "hybrid":
            hits = _hits_from_rows(self._hybrid_rows(query, query_vector, filters, top_k), method)
        elif method == "hybrid_graph":
            hybrid_rows = self._hybrid_rows(query, query_vector, filters, top_k)
            rows = self._with_graph_passages(hybrid_rows, query_vector, filters, top_k)
            hits = _hits_from_rows(rows, method)
        else:
            raise ValueError(f"Unknown method {method}")

        latency = timer.ms()
        label, explanation = METHOD_LABELS[method]
        return MethodResult(
            method=method,
            label=label,
            explanation=explanation,
            latency_ms=latency,
            hits=hits,
            unique_chunk_ids=[hit.chunk_id for hit in hits],
        )

    def compare(self, query: str, filters: SearchFilters, top_k: int) -> ComparisonResponse:
        methods: list[SearchMethod] = [
            "postgres_fts",
            "postgres_pgvector",
            "qdrant_dense",
            "hybrid",
            "hybrid_graph",
        ]
        results = [self.run_method(method, query, filters, top_k) for method in methods]
        on_topic = self.on_topic(query)
        if not on_topic:
            for result in results:
                result.hits, result.unique_chunk_ids = [], []
        sets = {result.method: set(result.unique_chunk_ids) for result in results}
        for result in results:
            others = set().union(*(ids for method, ids in sets.items() if method != result.method))
            for hit in result.hits:
                hit.unique_to_method = hit.chunk_id not in others
            result.unique_chunk_ids = [hit.chunk_id for hit in result.hits if hit.unique_to_method]
        overlap_notes = [
            "All five methods search the same 40 mock passages, with the same filters and the same numbers for similarity.",
            "Every method returns at most the same number of passages. Passages from the knowledge graph replace weaker ones; they are not extra.",
            "No method is assumed to be better. Search Accuracy measures all five on 10 questions.",
        ]
        return ComparisonResponse(
            query=query,
            filters=filters,
            embedding_model_id=self.embedder.model_id,
            top_k=top_k,
            on_topic=on_topic,
            methods=results,
            overlap_notes=overlap_notes,
        )
