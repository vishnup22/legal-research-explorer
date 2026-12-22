from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.integration.conftest import sign_in


def test_reviews_survive_a_restart_and_old_data_does_not(app: FastAPI) -> None:
    """Startup loads the mock collection again. Saved attorney work must not change."""
    from app.main import state

    with TestClient(app) as client:
        sign_in(client)
        question = {"question": "When may a late proposal still be considered?"}
        run = client.post("/api/pipeline/run", json=question).json()
        path = f"/api/pipeline/{run['run_id']}"
        reviewed = client.post(f"{path}/review", json={"reviewed": True}).json()
        client.post("/api/facts/new-review")
        client.post("/api/facts/review", json={"item_id": "F-relief", "approval": "approved"})
        facts = client.get("/api/facts").json()
        runs = client.get("/api/pipeline").json()
        documents = client.get("/api/documents").json()
        graph = client.get("/api/database/graph").json()["graph"]

        # Data left by an earlier version must not outlive its correction.
        with state.postgres.pool.connection() as conn:
            conn.execute("UPDATE documents SET outcome = 'old', agency = 'old', decision_date = '1999-01-01'")
        with state.neo4j.driver.session() as session:
            session.run(
                "MATCH (a:Decision {id: 'mock-fendaro'}) CREATE (a)-[:CITES_DECISION]->(:Decision {id: 'old'})"
            ).consume()
        assert client.get("/api/documents").json() != documents

    with TestClient(app) as restarted:
        sign_in(restarted)
        assert restarted.get(path).json() == reviewed
        assert restarted.get("/api/facts").json() == facts
        assert restarted.get("/api/pipeline").json() == runs
        assert restarted.get("/api/documents").json() == documents
        assert restarted.get("/api/health").json()["loaded"] == {"documents": 8, "passages": 40}
        reloaded = restarted.get("/api/database/graph").json()["graph"]
        for part in ("nodes", "edges"):
            assert {item["id"] for item in reloaded[part]} == {item["id"] for item in graph[part]}
