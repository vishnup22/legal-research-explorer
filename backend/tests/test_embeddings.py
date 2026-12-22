from app.embeddings.mock import MockEmbeddingProvider


def test_embeddings_are_deterministic_and_normalized() -> None:
    model = MockEmbeddingProvider(dimensions=48)
    first = model.embed("unequal discussions with offerors")
    second = model.embed("unequal discussions with offerors")
    assert first == second
    assert len(first) == 48
    norm = sum(value * value for value in first) ** 0.5
    assert abs(norm - 1.0) < 1e-6


def test_related_legal_phrases_are_closer_than_unrelated() -> None:
    model = MockEmbeddingProvider(dimensions=48)
    query = model.embed("unequal discussions")
    close = model.embed("The agency conducted unequal discussions with one offeror.")
    far = model.embed("small business set-aside size status construction")

    def cosine(left: list[float], right: list[float]) -> float:
        return sum(a * b for a, b in zip(left, right, strict=True))

    assert cosine(query, close) > cosine(query, far)


def test_ideas_match_whole_words_only() -> None:
    model = MockEmbeddingProvider(dimensions=48)
    assert model.embed("related translation")[0] == 0
    assert model.embed("late filing")[0] > 0
