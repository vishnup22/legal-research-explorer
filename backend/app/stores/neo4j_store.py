from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from neo4j import Driver, GraphDatabase, ManagedTransaction, Session
from neo4j.exceptions import ServiceUnavailable

from app.models import GraphEdge, GraphNode, GraphView, LegalDocument
from app.settings import settings


class Neo4jStore:
    def __init__(self) -> None:
        self.driver: Driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
            connection_timeout=3,
            connection_acquisition_timeout=5,
            # Reads use managed transactions, which try again after a dropped connection.
            max_transaction_retry_time=5,
        )

    def close(self) -> None:
        self.driver.close()

    @contextmanager
    def _session(self) -> Iterator[Session]:
        try:
            with self.driver.session() as session:
                yield session
        except ValueError as exc:
            # The driver raises this instead of its own error when the server's name is gone,
            # which is what happens when the Neo4j container stops.
            if "Cannot resolve address" in str(exc):
                raise ServiceUnavailable(str(exc)) from exc  # type: ignore[no-untyped-call]
            raise

    def ping(self) -> None:
        with self._session():
            self.driver.verify_connectivity()

    def load(self, documents: list[LegalDocument]) -> None:
        """Build the graph again in one transaction, so no earlier link or decision can remain."""
        with self._session() as session:
            session.run("CREATE CONSTRAINT decision_id IF NOT EXISTS FOR (d:Decision) REQUIRE d.id IS UNIQUE")
            session.run("CREATE CONSTRAINT party_name IF NOT EXISTS FOR (p:Party) REQUIRE p.name IS UNIQUE")
            session.run("CREATE CONSTRAINT issue_name IF NOT EXISTS FOR (i:Issue) REQUIRE i.name IS UNIQUE")
            session.run("CREATE CONSTRAINT authority_name IF NOT EXISTS FOR (a:Authority) REQUIRE a.name IS UNIQUE")
            session.run("CREATE CONSTRAINT chunk_id IF NOT EXISTS FOR (c:Chunk) REQUIRE c.id IS UNIQUE")
            session.execute_write(_rebuild, documents)

    def graph(self, document_id: str | None = None) -> GraphView:
        query = """
            MATCH (n)
            WHERE $document_id IS NULL
               OR n.id = $document_id
               OR n.document_id = $document_id
               OR EXISTS {
                    MATCH (d:Decision {id: $document_id})-[*1..2]-(n)
               }
            OPTIONAL MATCH (n)-[r]->(m)
            WHERE $document_id IS NULL
               OR m.id = $document_id
               OR m.document_id = $document_id
               OR EXISTS {
                    MATCH (d:Decision {id: $document_id})-[*1..2]-(m)
               }
            RETURN n, r, m
            LIMIT 400
        """
        nodes: dict[str, GraphNode] = {}
        edges: dict[str, GraphEdge] = {}
        with self._session() as session:
            records = session.execute_read(lambda tx: list(tx.run(query, document_id=document_id)))
            for record in records:
                node = record["n"]
                if node is not None:
                    node_id = _node_id(node)
                    nodes[node_id] = GraphNode(
                        id=node_id,
                        label=_node_label(node),
                        kind=next(iter(node.labels), "Node"),
                        properties=dict(node),
                    )
                rel = record["r"]
                other = record["m"]
                if rel is not None and other is not None and node is not None:
                    source = _node_id(node)
                    target = _node_id(other)
                    nodes[target] = GraphNode(
                        id=target,
                        label=_node_label(other),
                        kind=next(iter(other.labels), "Node"),
                        properties=dict(other),
                    )
                    edge_id = f"{source}-{rel.type}-{target}"
                    edges[edge_id] = GraphEdge(
                        id=edge_id,
                        source=source,
                        target=target,
                        relation=rel.type,
                        # A party's role, or the point a decision is cited for.
                        detail=rel.get("role") or rel.get("context"),
                    )
        explanation = (
            "A legal knowledge graph stores relationships, not just documents. A decision "
            "can involve parties, address issues, apply authorities, and cite other decisions. "
            "Graph expansion starts from retrieved passages and walks those relationships to "
            "find related material an attorney would expect to see together."
        )
        return GraphView(nodes=list(nodes.values()), edges=list(edges.values()), explanation=explanation)

    def related_decisions(self, document_ids: list[str]) -> list[dict[str, Any]]:
        """Decisions one step away from the given ones, with the relationship that links them."""
        if not document_ids:
            return []
        query = """
            MATCH (d:Decision)-[r:CITES_DECISION]->(related:Decision)
            WHERE d.id IN $document_ids
            RETURN d.id AS seed_id, d.docket AS seed_docket, related.id AS related_id,
                   'cites' AS relation, r.context AS detail
            UNION
            MATCH (d:Decision)-[:ADDRESSES]->(i:Issue)<-[:ADDRESSES]-(related:Decision)
            WHERE d.id IN $document_ids AND related.id <> d.id
            RETURN d.id AS seed_id, d.docket AS seed_docket, related.id AS related_id,
                   'shares_issue' AS relation, i.name AS detail
        """
        with self._session() as session:
            return session.execute_read(
                lambda tx: [dict(record) for record in tx.run(query, document_ids=document_ids)]
            )

    def explain(self) -> str:
        return (
            "Neo4j stores the legal knowledge graph. Nodes are decisions, parties, issues, "
            "authorities, and chunks. Edges say how those things relate, such as CITES, "
            "ADDRESSES, or INVOLVES. This is useful when a question needs related decisions, "
            "not only similar wording."
        )


def _rebuild(tx: ManagedTransaction, documents: list[LegalDocument]) -> None:
    tx.run("MATCH (n) DETACH DELETE n").consume()
    for document in documents:
        tx.run(
            """
            CREATE (d:Decision {
                id: $id, citation: $citation, title: $title, docket: $docket,
                agency: $agency, outcome: $outcome
            })
            FOREACH (party IN $parties |
                MERGE (p:Party {name: party.name})
                CREATE (d)-[:INVOLVES {role: party.role}]->(p))
            FOREACH (rule IN $rules |
                MERGE (a:Authority {name: rule})
                CREATE (d)-[:APPLIES]->(a))
            FOREACH (citation IN $citations |
                MERGE (t:CitationTarget {name: citation.target})
                CREATE (d)-[:CITES {context: citation.context}]->(t))
            FOREACH (issue IN $issues |
                MERGE (i:Issue {name: issue})
                CREATE (d)-[:ADDRESSES]->(i))
            FOREACH (chunk IN $chunks |
                CREATE (:Chunk {id: chunk.id, text: chunk.text, document_id: $id})-[:PART_OF]->(d))
            """,
            id=document.id,
            citation=document.citation,
            title=document.title,
            docket=document.docket,
            agency=document.agency,
            outcome=document.outcome,
            parties=[
                {"role": "PROTESTER", "name": document.protester},
                {"role": "AGENCY", "name": document.agency},
                {"role": "AWARDEE", "name": document.awardee},
            ],
            rules=document.statutes,
            citations=[{"target": c.to_citation, "context": c.context} for c in document.citations],
            issues=document.issues,
            chunks=[{"id": chunk.id, "text": chunk.text} for chunk in document.chunks],
        ).consume()
    tx.run(
        """
        MATCH (d:Decision)-[r:CITES]->(t:CitationTarget)
        MATCH (other:Decision {docket: t.name})
        CREATE (d)-[:CITES_DECISION {context: r.context}]->(other)
        """
    ).consume()


def _node_id(node: Any) -> str:
    labels = set(node.labels)
    if "Decision" in labels:
        return f"decision:{node.get('id')}"
    if "Chunk" in labels:
        return f"chunk:{node.get('id')}"
    if "Party" in labels:
        return f"party:{node.get('name')}"
    if "Issue" in labels:
        return f"issue:{node.get('name')}"
    if "Authority" in labels:
        return f"authority:{node.get('name')}"
    if "CitationTarget" in labels:
        return f"citation:{node.get('name')}"
    return f"node:{node.element_id}"


def _node_label(node: Any) -> str:
    return str(
        node.get("citation")
        or node.get("name")
        or node.get("title")
        or node.get("id")
        or "node"
    )
