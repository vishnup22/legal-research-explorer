from app.services.metrics import mrr, ndcg_at_k, precision_at_k, recall_at_k


def test_recall_precision_mrr_ndcg() -> None:
    retrieved = ["a", "b", "c"]
    relevant = {"b", "d"}
    assert recall_at_k(retrieved, relevant, 3) == 0.5
    assert precision_at_k(retrieved, relevant, 3) == 1 / 3
    assert mrr(retrieved, relevant) == 0.5
    assert ndcg_at_k(["b", "a"], {"b": 3, "a": 1}, 2) > 0.9


def test_precision_counts_missing_results_as_misses() -> None:
    """Regression: a method that returned 4 of 5 results was scored out of 4, which raised
    full-text search's precision above what it found."""
    assert precision_at_k(["a", "b", "x", "y"], {"a", "b"}, 5) == 2 / 5
    assert precision_at_k([], {"a"}, 5) == 0.0
