from __future__ import annotations

import uuid

from app.corpus.mock import GOLD_QUERIES, MOCK_DOCUMENTS
from app.models import BenchmarkReport, MethodBenchmark, MetricValue, SearchFilters, SearchMethod
from app.services.metrics import mrr, ndcg_at_k, precision_at_k, recall_at_k
from app.services.resources import process_memory_mb
from app.services.search import SearchService


def _mean(name: str, values: list[float], unit: str = "") -> MetricValue:
    return MetricValue(name=name, value=round(sum(values) / len(values), 4), unit=unit)


KIND_LABELS = {"direct": "direct questions", "cited_authority": "cited-authority questions"}


def _graph_notes(hybrid: MethodBenchmark, graph: MethodBenchmark) -> list[str]:
    """State the measured effect of graph links, including when it is zero or negative."""
    before = {metric.name: metric.value for metric in hybrid.metrics}
    after = {metric.name: metric.value for metric in graph.metrics}
    return [
        f"Adding the knowledge graph to hybrid search moved recall on {label} "
        f"from {before[f'recall@k ({label})']:.2f} to {after[f'recall@k ({label})']:.2f}."
        for label in KIND_LABELS.values()
    ]


class BenchmarkService:
    def __init__(self, search: SearchService) -> None:
        self.search = search

    def run(self, top_k: int = 5) -> BenchmarkReport:
        methods: list[SearchMethod] = [
            "postgres_fts",
            "postgres_pgvector",
            "qdrant_dense",
            "hybrid",
            "hybrid_graph",
        ]
        method_reports: list[MethodBenchmark] = []
        # One process serves every method, so its memory cannot be split between them. It is
        # measured once and reported for each, so that every method shows the same number.
        memory = process_memory_mb()
        for method in methods:
            recalls: list[float] = []
            precisions: list[float] = []
            mrrs: list[float] = []
            ndcgs: list[float] = []
            latencies: list[float] = []
            per_query: list[dict[str, object]] = []
            recall_by_kind: dict[str, list[float]] = {"direct": [], "cited_authority": []}
            for gold in GOLD_QUERIES:
                result = self.search.run_method(method, gold.query, SearchFilters(), top_k)
                retrieved = [hit.chunk_id for hit in result.hits]
                relevant = set(gold.relevant_chunk_ids)
                rec = recall_at_k(retrieved, relevant, top_k)
                prec = precision_at_k(retrieved, relevant, top_k)
                rr = mrr(retrieved, relevant)
                ndcg = ndcg_at_k(retrieved, gold.graded, top_k)
                recalls.append(rec)
                recall_by_kind[gold.kind].append(rec)
                precisions.append(prec)
                mrrs.append(rr)
                ndcgs.append(ndcg)
                latencies.append(result.latency_ms)
                per_query.append(
                    {
                        "query_id": gold.id,
                        "query": gold.query,
                        "kind": gold.kind,
                        "retrieved": retrieved,
                        "added_by_graph": [hit.chunk_id for hit in result.hits if hit.graph_reason],
                        "recall": rec,
                        "precision": prec,
                        "mrr": rr,
                        "ndcg": ndcg,
                        "latency_ms": result.latency_ms,
                    }
                )
            metrics = [
                _mean("recall@k", recalls),
                *(_mean(f"recall@k ({label})", recall_by_kind[kind]) for kind, label in KIND_LABELS.items()),
                _mean("precision@k", precisions),
                _mean("mrr", mrrs),
                _mean("ndcg@k", ndcgs),
                _mean("mean_latency_ms", latencies, "ms"),
                _mean("memory_mb", [memory], "MB"),
            ]
            method_reports.append(MethodBenchmark(method=method, metrics=metrics, per_query=per_query))
        by_method = {report.method: report for report in method_reports}
        return BenchmarkReport(
            run_id=str(uuid.uuid4()),
            embedding_model_id=self.search.embedder.model_id,
            corpus_size_chunks=sum(len(document.chunks) for document in MOCK_DOCUMENTS),
            queries=GOLD_QUERIES,
            methods=method_reports,
            notes=[
                *_graph_notes(by_method["hybrid"], by_method["hybrid_graph"]),
                "Cited-authority questions need a passage from a second decision that the first one cites. They were written to test the knowledge graph, so they show whether its links work, not how often attorneys need them.",
                "The questions and their correct answers were written for this mock collection. Results on real decisions would differ.",
                "Speed depends on this computer and changes from run to run.",
            ],
        )
