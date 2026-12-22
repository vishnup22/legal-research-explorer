from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, LiteralString

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.models import MIN_SIMILARITY, LegalDocument, SearchFilters
from app.settings import settings

SCHEMA_SQL = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    citation TEXT NOT NULL,
    title TEXT NOT NULL,
    docket TEXT NOT NULL,
    decision_date DATE NOT NULL,
    agency TEXT NOT NULL,
    protester TEXT NOT NULL,
    awardee TEXT NOT NULL,
    outcome TEXT NOT NULL,
    issues TEXT[] NOT NULL,
    statutes TEXT[] NOT NULL,
    full_text TEXT NOT NULL,
    provenance JSONB NOT NULL,
    metadata JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS paragraphs (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    para_index INTEGER NOT NULL,
    text TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    paragraph_id TEXT NOT NULL REFERENCES paragraphs(id) ON DELETE CASCADE,
    chunk_index INTEGER NOT NULL,
    text TEXT NOT NULL,
    token_count INTEGER NOT NULL,
    embedding vector(48) NOT NULL,
    tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED
);

CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON chunks USING GIN (tsv);
CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw_idx
    ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS documents_agency_idx ON documents (agency);
CREATE INDEX IF NOT EXISTS documents_outcome_idx ON documents (outcome);

CREATE TABLE IF NOT EXISTS citations (
    id SERIAL PRIMARY KEY,
    from_document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    to_citation TEXT NOT NULL,
    context TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_metadata (
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (document_id, key)
);

CREATE TABLE IF NOT EXISTS fact_records (
    case_id TEXT PRIMARY KEY,
    payload JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id TEXT PRIMARY KEY,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""


# Saved attorney work: how to insert, read, lock, and update one record of each kind.
_SAVED: dict[str, dict[str, LiteralString]] = {
    "fact_records": {
        "insert": "INSERT INTO fact_records (case_id, payload) VALUES (%s, %s::jsonb) ON CONFLICT DO NOTHING",
        "select": "SELECT payload FROM fact_records WHERE case_id = %s",
        "lock": "SELECT payload FROM fact_records WHERE case_id = %s FOR UPDATE",
        "update": "UPDATE fact_records SET payload = %s::jsonb, updated_at = NOW() WHERE case_id = %s",
    },
    "pipeline_runs": {
        "insert": "INSERT INTO pipeline_runs (run_id, payload) VALUES (%s, %s::jsonb) ON CONFLICT DO NOTHING",
        "select": "SELECT payload FROM pipeline_runs WHERE run_id = %s",
        "lock": "SELECT payload FROM pipeline_runs WHERE run_id = %s FOR UPDATE",
        "update": "UPDATE pipeline_runs SET payload = %s::jsonb WHERE run_id = %s",
    },
}


@dataclass
class SavedEdit:
    payload: dict[str, Any]
    # Extra records to keep, written in the same transaction as the edit.
    copies: dict[str, dict[str, Any]] = field(default_factory=dict)


class PostgresStore:
    def __init__(self) -> None:
        # check: replace a connection that a database restart has closed, before using it.
        self.pool = ConnectionPool(
            conninfo=settings.postgres_dsn,
            min_size=1,
            max_size=8,
            open=False,
            timeout=5,
            check=ConnectionPool.check_connection,
        )

    def open(self) -> None:
        self.pool.open()
        with self.pool.connection() as conn:
            conn.execute(SCHEMA_SQL)
            conn.commit()

    def close(self) -> None:
        self.pool.close()

    def ping(self) -> None:
        with self.pool.connection(timeout=3) as conn:
            conn.execute("SELECT 1")

    def replace_documents(
        self, documents: list[LegalDocument], embeddings: dict[str, list[float]]
    ) -> None:
        """Load the collection exactly as written, in one transaction. Saved reviews are separate."""
        with self.pool.connection() as conn, conn.cursor() as cur:
            # CASCADE reaches only the tables that refer to documents.
            cur.execute("TRUNCATE documents RESTART IDENTITY CASCADE")
            for document in documents:
                cur.execute(
                    """
                    INSERT INTO documents (
                        id, citation, title, docket, decision_date, agency, protester, awardee,
                        outcome, issues, statutes, full_text, provenance, metadata
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        document.id,
                        document.citation,
                        document.title,
                        document.docket,
                        document.decision_date,
                        document.agency,
                        document.protester,
                        document.awardee,
                        document.outcome,
                        document.issues,
                        document.statutes,
                        document.full_text,
                        json.dumps(document.provenance.model_dump()),
                        json.dumps(document.metadata),
                    ),
                )
                cur.executemany(
                    "INSERT INTO paragraphs (id, document_id, para_index, text) VALUES (%s, %s, %s, %s)",
                    [(p.id, p.document_id, p.para_index, p.text) for p in document.paragraphs],
                )
                cur.executemany(
                    """
                    INSERT INTO chunks (
                        id, document_id, paragraph_id, chunk_index, text, token_count, embedding
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s::vector)
                    """,
                    [
                        (
                            chunk.id,
                            chunk.document_id,
                            chunk.paragraph_id,
                            chunk.chunk_index,
                            chunk.text,
                            chunk.token_count,
                            json.dumps(embeddings[chunk.id]),
                        )
                        for chunk in document.chunks
                    ],
                )
                cur.executemany(
                    "INSERT INTO citations (from_document_id, to_citation, context) VALUES (%s, %s, %s)",
                    [(c.from_document_id, c.to_citation, c.context) for c in document.citations],
                )
                cur.executemany(
                    "INSERT INTO document_metadata (document_id, key, value) VALUES (%s, %s, %s)",
                    [(document.id, key, value) for key, value in document.metadata.items()],
                )

    def _fetchall(self, sql: str, params: tuple[Any, ...] | list[Any] | None = None) -> list[dict[str, Any]]:
        with self.pool.connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, params)
                return [dict(row) for row in cur.fetchall()]

    def _fetchone(self, sql: str, params: tuple[Any, ...] | list[Any] | None = None) -> dict[str, Any] | None:
        with self.pool.connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(sql, params)
                row = cur.fetchone()
                return dict(row) if row is not None else None

    def list_documents(self) -> list[dict[str, Any]]:
        return self._fetchall(
                """
                SELECT id, citation, title, docket, decision_date, agency, protester, awardee,
                       outcome, issues, statutes, provenance, metadata
                FROM documents
                ORDER BY decision_date, citation
                """
        )

    def get_document_bundle(self, document_id: str) -> dict[str, Any] | None:
        document = self._fetchone("SELECT * FROM documents WHERE id = %s", (document_id,))
        if document is None:
            return None
        return {
            "document": document,
            "paragraphs": self._fetchall(
                "SELECT * FROM paragraphs WHERE document_id = %s ORDER BY para_index",
                (document_id,),
            ),
            "chunks": self._fetchall(
                """
                SELECT id, document_id, paragraph_id, chunk_index, text, token_count,
                       embedding::text AS embedding
                FROM chunks WHERE document_id = %s ORDER BY chunk_index
                """,
                (document_id,),
            ),
            "citations": self._fetchall(
                "SELECT from_document_id, to_citation, context FROM citations WHERE from_document_id = %s",
                (document_id,),
            ),
            "metadata": self._fetchall(
                "SELECT key, value FROM document_metadata WHERE document_id = %s ORDER BY key",
                (document_id,),
            ),
        }

    def table_preview(self, table: str, limit: int = 50) -> dict[str, Any]:
        allowed = {
            "documents": "SELECT id, citation, title, agency, outcome, docket FROM documents ORDER BY citation LIMIT %s",
            "paragraphs": "SELECT id, document_id, para_index, text FROM paragraphs ORDER BY document_id, para_index LIMIT %s",
            "chunks": "SELECT id, document_id, chunk_index, token_count, text FROM chunks ORDER BY document_id, chunk_index LIMIT %s",
            "citations": "SELECT id, from_document_id, to_citation, context FROM citations ORDER BY id LIMIT %s",
            "document_metadata": "SELECT document_id, key, value FROM document_metadata ORDER BY document_id, key LIMIT %s",
        }
        if table not in allowed:
            raise ValueError("Unknown table")
        rows = self._fetchall(allowed[table], (limit,))
        return {"table": table, "rows": rows, "row_count": len(rows)}

    def embedding_for_chunk(self, chunk_id: str) -> dict[str, Any] | None:
        return self._fetchone(
            """
            SELECT c.id, c.document_id, c.text, c.embedding::text AS embedding, d.citation
            FROM chunks c JOIN documents d ON d.id = c.document_id
            WHERE c.id = %s
            """,
            (chunk_id,),
        )

    def all_embeddings(self) -> list[dict[str, Any]]:
        return self._fetchall(
            """
            SELECT c.id AS chunk_id, c.document_id, d.citation, c.text, c.embedding::text AS embedding
            FROM chunks c JOIN documents d ON d.id = c.document_id
            ORDER BY c.id
            """
        )

    def _filter_params(self, filters: SearchFilters) -> list[Any]:
        return [
            filters.agency,
            filters.agency,
            filters.outcome,
            filters.outcome,
            filters.document_id,
            filters.document_id,
            filters.issue,
            filters.issue,
        ]

    def search_fts(self, query: str, filters: SearchFilters, top_k: int) -> list[dict[str, Any]]:
        sql = """
            SELECT c.id AS chunk_id, c.document_id, d.citation, d.title, c.text AS passage,
                   ts_rank_cd(c.tsv, q.tsq) AS score,
                   d.agency, d.outcome
            FROM chunks c
            JOIN documents d ON d.id = c.document_id,
            LATERAL (
                SELECT CASE
                    WHEN plainto_tsquery('english', %s)::text = '' THEN ''::tsquery
                    ELSE replace(plainto_tsquery('english', %s)::text, ' & ', ' | ')::tsquery
                END AS tsq
            ) q
            WHERE c.tsv @@ q.tsq
              AND (%s::text IS NULL OR d.agency = %s)
              AND (%s::text IS NULL OR d.outcome = %s)
              AND (%s::text IS NULL OR d.id = %s)
              AND (%s::text IS NULL OR %s = ANY(d.issues))
            ORDER BY score DESC, c.id
            LIMIT %s
        """
        return self._fetchall(sql, [query, query, *self._filter_params(filters), top_k])

    def search_vector(self, embedding: list[float], filters: SearchFilters, top_k: int) -> list[dict[str, Any]]:
        vector_literal = json.dumps(embedding)
        sql = """
            SELECT c.id AS chunk_id, c.document_id, d.citation, d.title, c.text AS passage,
                   1 - (c.embedding <=> %s::vector) AS score,
                   d.agency, d.outcome
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE 1 - (c.embedding <=> %s::vector) > %s
              AND (%s::text IS NULL OR d.agency = %s)
              AND (%s::text IS NULL OR d.outcome = %s)
              AND (%s::text IS NULL OR d.id = %s)
              AND (%s::text IS NULL OR %s = ANY(d.issues))
            ORDER BY c.embedding <=> %s::vector, c.id
            LIMIT %s
        """
        return self._fetchall(
            sql,
            [
                vector_literal,
                vector_literal,
                MIN_SIMILARITY,
                *self._filter_params(filters),
                vector_literal,
                top_k,
            ],
        )

    def get_chunks(self, chunk_ids: list[str]) -> list[dict[str, Any]]:
        if not chunk_ids:
            return []
        rows = self._fetchall(
            """
            SELECT c.id AS chunk_id, c.document_id, d.citation, d.title, c.text AS passage,
                   d.agency, d.outcome
            FROM chunks c JOIN documents d ON d.id = c.document_id
            WHERE c.id = ANY(%s)
            """,
            (chunk_ids,),
        )
        by_id = {str(row["chunk_id"]): row for row in rows}
        return [by_id[chunk_id] for chunk_id in chunk_ids if chunk_id in by_id]

    def known_word_share(self, query: str, extra_words: str) -> float:
        """How many of the question's meaningful words are in the collection or in extra_words."""
        row = self._fetchone(
            """
            WITH asked AS (
                SELECT unnest(tsvector_to_array(to_tsvector('english', %s))) AS word
            ), known AS (
                SELECT unnest(tsvector_to_array(tsv)) AS word FROM chunks
                UNION
                SELECT unnest(tsvector_to_array(to_tsvector('english', concat_ws(' ', citation, agency, awardee))))
                FROM documents
                UNION
                SELECT unnest(tsvector_to_array(to_tsvector('english', %s)))
            )
            SELECT COUNT(*) AS asked, COUNT(*) FILTER (WHERE word IN (SELECT word FROM known)) AS known
            FROM asked
            """,
            (query, extra_words),
        )
        return int(row["known"]) / int(row["asked"]) if row and row["asked"] else 0.0

    def insert_json(self, table: str, key: str, payload: dict[str, Any]) -> None:
        """Save a new record. An existing one with the same key is left alone."""
        with self.pool.connection() as conn:
            conn.execute(_SAVED[table]["insert"], (key, json.dumps(payload)))

    def load_json(self, table: str, key: str) -> dict[str, Any] | None:
        row = self._fetchone(_SAVED[table]["select"], (key,))
        return dict(row["payload"]) if row else None

    @contextmanager
    def edit_json(self, table: str, key: str) -> Iterator[SavedEdit]:
        """Change a saved record while holding its lock, so that two changes at once both count."""
        statements = _SAVED[table]
        with self.pool.connection() as conn:
            row = conn.execute(statements["lock"], (key,)).fetchone()
            if row is None:
                raise LookupError(key)
            edit = SavedEdit(payload=dict(row[0]))
            yield edit
            conn.execute(statements["update"], (json.dumps(edit.payload), key))
            for copy_key, payload in edit.copies.items():
                conn.execute(statements["insert"], (copy_key, json.dumps(payload)))

    def list_pipeline_runs(self, limit: int, offset: int) -> list[dict[str, Any]]:
        return self._fetchall(
            """
            SELECT run_id, created_at, payload->>'question' AS question,
                   payload->>'workflow' AS workflow,
                   payload->>'attorney_review_status' AS attorney_review_status,
                   payload->>'reviewed_by' AS reviewed_by
            FROM pipeline_runs ORDER BY created_at DESC, run_id LIMIT %s OFFSET %s
            """,
            (limit, offset),
        )

    def count_pipeline_runs(self) -> int:
        row = self._fetchone("SELECT COUNT(*) AS n FROM pipeline_runs")
        return int(row["n"]) if row else 0

    def list_fact_records(self, case_id_prefix: str) -> list[dict[str, Any]]:
        return self._fetchall(
            """
            SELECT case_id, payload FROM fact_records
            WHERE starts_with(case_id, %s) ORDER BY updated_at DESC
            """,
            (case_id_prefix,),
        )

    def explain_representations(self) -> dict[str, str]:
        return {
            "postgresql": (
                "PostgreSQL stores each decision as rows: documents, paragraphs, chunks, "
                "citations, and metadata. These are the same words shown under Decisions."
            ),
            "full_text": (
                "Full-text search builds an index of the words in each passage. It is strong "
                "when a query uses the same terms as the decision, such as 'unequal discussions'."
            ),
            "pgvector": (
                "pgvector stores a numeric fingerprint of each passage beside the original text. "
                "Search then looks for passages whose fingerprints are closest to the question's "
                "fingerprint, even if the wording differs."
            ),
        }
