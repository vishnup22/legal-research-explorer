from __future__ import annotations

from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from app.models import MIN_SIMILARITY, LegalDocument, SearchFilters
from app.settings import settings


def _point_id(chunk_id: str) -> int:
    return int(chunk_id.encode("utf-8").hex(), 16) % (2**63 - 1)


# Given to each call, because this client ignores its own timeout setting for gRPC.
_TIMEOUT_SECONDS = 5


class QdrantStore:
    def __init__(self) -> None:
        # gRPC, because this client's REST calls add about 40 ms of connection delay to a search
        # that takes under 1 ms. That would make the latency comparison unfair to Qdrant.
        self.client = QdrantClient(url=settings.qdrant_url, timeout=_TIMEOUT_SECONDS, prefer_grpc=True)

    def ping(self) -> None:
        self.client.get_collections()

    def replace_documents(
        self, documents: list[LegalDocument], embeddings: dict[str, list[float]]
    ) -> None:
        """Build the collection again, so nothing from an earlier version can remain."""
        self.client.delete_collection(settings.qdrant_collection)
        self.client.create_collection(
            collection_name=settings.qdrant_collection,
            vectors_config=qmodels.VectorParams(
                size=settings.embedding_dim, distance=qmodels.Distance.COSINE
            ),
        )
        points = [
            qmodels.PointStruct(
                id=_point_id(chunk.id),
                vector=embeddings[chunk.id],
                payload={
                    "chunk_id": chunk.id,
                    "document_id": document.id,
                    "citation": document.citation,
                    "title": document.title,
                    "passage": chunk.text,
                    "agency": document.agency,
                    "outcome": document.outcome,
                    "issues": document.issues,
                },
            )
            for document in documents
            for chunk in document.chunks
        ]
        self.client.upsert(collection_name=settings.qdrant_collection, points=points, wait=True)

    def _filter(self, filters: SearchFilters) -> qmodels.Filter | None:
        must: list[qmodels.Condition] = []
        if filters.agency:
            must.append(
                qmodels.FieldCondition(key="agency", match=qmodels.MatchValue(value=filters.agency))
            )
        if filters.outcome:
            must.append(
                qmodels.FieldCondition(key="outcome", match=qmodels.MatchValue(value=filters.outcome))
            )
        if filters.document_id:
            must.append(
                qmodels.FieldCondition(
                    key="document_id", match=qmodels.MatchValue(value=filters.document_id)
                )
            )
        if filters.issue:
            must.append(
                qmodels.FieldCondition(key="issues", match=qmodels.MatchValue(value=filters.issue))
            )
        if not must:
            return None
        return qmodels.Filter(must=must)

    def search(self, embedding: list[float], filters: SearchFilters, top_k: int) -> list[dict[str, Any]]:
        results = self.client.search(
            collection_name=settings.qdrant_collection,
            query_vector=embedding,
            query_filter=self._filter(filters),
            limit=top_k,
            # PostgreSQL keeps only scores above MIN_SIMILARITY. The nudge makes Qdrant do the
            # same whether or not its threshold keeps a score equal to it.
            score_threshold=MIN_SIMILARITY + 1e-9,
            with_payload=True,
            timeout=_TIMEOUT_SECONDS,
        )
        hits: list[dict[str, Any]] = []
        for item in results:
            payload = item.payload or {}
            hits.append(
                {
                    "chunk_id": payload.get("chunk_id"),
                    "document_id": payload.get("document_id"),
                    "citation": payload.get("citation"),
                    "title": payload.get("title"),
                    "passage": payload.get("passage"),
                    "score": float(item.score),
                    "agency": payload.get("agency"),
                    "outcome": payload.get("outcome"),
                }
            )
        return hits

    def point_for_chunk(self, chunk_id: str) -> dict[str, Any] | None:
        numeric_id = _point_id(chunk_id)
        records = self.client.retrieve(
            collection_name=settings.qdrant_collection,
            ids=[numeric_id],
            with_payload=True,
            with_vectors=True,
            timeout=_TIMEOUT_SECONDS,
        )
        if not records:
            return None
        record = records[0]
        vector = record.vector
        values: list[float] = []
        raw: list[object] = []
        if isinstance(vector, list):
            raw = list(vector)
        elif isinstance(vector, dict):
            first = next(iter(vector.values()), [])
            if isinstance(first, list):
                raw = list(first)
        values = [float(item) for item in raw if isinstance(item, int | float)]
        return {
            "chunk_id": chunk_id,
            "point_id": numeric_id,
            "payload": record.payload,
            "vector": values,
        }

    def explain(self) -> str:
        return (
            "Qdrant is a specialized vector database. It stores the same passage fingerprints "
            "used by pgvector, plus a short payload with the citation and filter fields. "
            "It is built to find nearest neighbors quickly. In this demonstration it uses the "
            "same chunks, filters, and embedding model as PostgreSQL so the comparison stays fair."
        )
