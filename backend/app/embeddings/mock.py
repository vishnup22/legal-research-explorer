from __future__ import annotations

import hashlib
import math
import re

from app.settings import settings

CONCEPTS: list[tuple[str, tuple[str, ...]]] = [
    ("late_submission", ("late", "untimely", "deadline", "clock", "submitted after")),
    ("proposal_timing", ("proposal", "offer", "submission", "received")),
    ("discussions", ("discussions", "interchanges", "clarifications")),
    ("unequal_treatment", ("unequal", "disparate", "favoritism")),
    ("conflict_of_interest", ("conflict", "organizational conflict")),
    ("price_realism", ("price", "realism", "unrealistically low", "compensation")),
    ("key_personnel", ("key personnel", "substitution", "resume")),
    ("past_performance", ("past performance", "relevancy", "referenced contract")),
    ("small_business", ("small business", "set-aside", "set aside")),
    ("technical_evaluation", ("technical", "evaluation", "unreasonable", "record")),
    ("prejudice", ("prejudice", "competitive prejudice", "chance of award")),
    ("sustain", ("sustain", "sustained")),
    ("deny", ("deny", "denied")),
    ("best_value", ("best-value", "best value", "tradeoff", "trade-off")),
    ("cyber", ("cyber", "cybersecurity")),
    ("construction", ("construction", "facilities")),
]


_COMMON_WORDS = frozenset(
    "a an and are as at be because been but by can could did do does for from had has have how if in "
    "into is it its may not of on or our should so than that the their then there this to under was "
    "we were what when where whether which while who why will with would".split()
)


def _tokenize(text: str) -> list[str]:
    return [word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in _COMMON_WORDS]


def _phrase_count(phrase: str, lowered: str) -> int:
    """Whole words only, so that "late" is not found inside "related"."""
    return len(re.findall(rf"\b{re.escape(phrase)}(?:s|d|ed)?\b", lowered))


def _stable_unit(token: str, salt: str) -> float:
    digest = hashlib.sha256(f"{salt}:{token}".encode()).digest()
    integer = int.from_bytes(digest[:8], "big")
    return (integer / 2**64) * 2.0 - 1.0


class MockEmbeddingProvider:
    """A repeatable word-based stand-in for an AI embedding model."""

    def __init__(self, dimensions: int | None = None) -> None:
        self.model_id = settings.mock_embedding_model_id
        self.dimensions = dimensions or settings.embedding_dim

    def embed(self, text: str) -> list[float]:
        lowered = text.lower()
        vector = [0.0] * self.dimensions
        concept_slots = min(len(CONCEPTS), self.dimensions)
        for index, (_name, phrases) in enumerate(CONCEPTS[:concept_slots]):
            score = 0.0
            for phrase in phrases:
                if count := _phrase_count(phrase, lowered):
                    score += 1.0 + (0.15 * count)
            vector[index] = score

        tokens = _tokenize(text)
        hash_start = concept_slots
        hash_width = max(self.dimensions - hash_start, 1)
        for token in tokens:
            slot = hash_start + (
                int(hashlib.sha256(token.encode("utf-8")).hexdigest(), 16) % hash_width
            )
            vector[slot] += _stable_unit(token, self.model_id)

        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [round(value / norm, 8) for value in vector]

    def explain(self) -> str:
        return (
            "These numbers come from a simple, repeatable rule, not from an AI model. The first "
            "values count familiar legal ideas such as late submission, discussions, and "
            "conflicts of interest. The rest are a fingerprint of the words in the passage. "
            "pgvector and Qdrant store the same numbers, so the comparison between them is fair."
        )
