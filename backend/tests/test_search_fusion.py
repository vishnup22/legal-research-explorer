from app.services.search import graph_slots, rank_graph_links, reciprocal_rank_fusion


def test_rrf_prefers_items_ranked_high_in_both_lists() -> None:
    lexical = [
        {"chunk_id": "a", "document_id": "d", "citation": "c", "title": "t", "passage": "p"},
        {"chunk_id": "b", "document_id": "d", "citation": "c", "title": "t", "passage": "p"},
    ]
    semantic = [
        {"chunk_id": "b", "document_id": "d", "citation": "c", "title": "t", "passage": "p"},
        {"chunk_id": "c", "document_id": "d", "citation": "c", "title": "t", "passage": "p"},
    ]
    fused = reciprocal_rank_fusion([lexical, semantic], top_k=3)
    assert fused[0]["chunk_id"] == "b"


def test_graph_passages_share_the_same_limit() -> None:
    assert [graph_slots(k) for k in (1, 2, 3, 5, 10)] == [0, 0, 1, 2, 4]


def test_citations_outrank_shared_issues_from_the_same_decision() -> None:
    def link(seed: str, related: str, relation: str) -> dict[str, str]:
        return {"seed_id": seed, "related_id": related, "relation": relation, "detail": "x"}

    links = [link("a", "c", "shares_issue"), link("b", "e", "shares_issue"), link("a", "d", "cites")]
    assert [item["related_id"] for item in rank_graph_links(links, ["a", "b"])] == ["d", "c", "e"]
