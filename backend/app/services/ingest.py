from __future__ import annotations

from app.corpus.mock import MOCK_DOCUMENTS
from app.embeddings.mock import MockEmbeddingProvider
from app.stores.neo4j_store import Neo4jStore
from app.stores.postgres import PostgresStore
from app.stores.qdrant_store import QdrantStore


def load_collection(
    postgres: PostgresStore, qdrant: QdrantStore, neo4j: Neo4jStore, embedder: MockEmbeddingProvider
) -> dict[str, int]:
    """Put the mock collection in all three databases. Saved attorney work is never touched."""
    embeddings = {
        chunk.id: embedder.embed(chunk.text) for document in MOCK_DOCUMENTS for chunk in document.chunks
    }
    postgres.replace_documents(MOCK_DOCUMENTS, embeddings)
    qdrant.replace_documents(MOCK_DOCUMENTS, embeddings)
    neo4j.load(MOCK_DOCUMENTS)
    return {"documents": len(MOCK_DOCUMENTS), "passages": len(embeddings)}
