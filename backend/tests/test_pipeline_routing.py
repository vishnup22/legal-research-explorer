import pytest

from app.corpus.mock import LIMITATIONS
from app.services.pipeline import comparison_subject, draft_answer, route_question


def test_routing_selects_fact_workflow() -> None:
    routed = route_question("Which parties requested relief?")
    assert routed.workflow == "fact_constrained_review"


def test_draft_uses_whole_passages_and_only_those() -> None:
    passage = "The agency server recorded receipt at 2:04 p.m. " * 12
    result = draft_answer([{"citation": "MOCK-106", "passage": passage}])
    assert result["citations"] == ["MOCK-106"]
    assert passage in result["answer"]
    assert "No AI model" in result["answer"]
    assert draft_answer([])["citations"] == []


def test_draft_gives_the_paragraph_and_marks_graph_passages() -> None:
    """Regression: passages added through citations read as if they matched the question."""
    found = {"citation": "MOCK-106, Harquinda Systems (mock)", "chunk_id": "mock-harquinda-c4", "passage": "A."}
    linked = {
        "citation": "MOCK-105, Brennivar Medical (mock)",
        "chunk_id": "mock-brennivar-c5",
        "passage": "B.",
        "graph_reason": "Cited by MOCK-106. Cited for prejudice.",
    }
    lines = draft_answer([found, linked])["answer"].splitlines()
    assert "- MOCK-106, Harquinda Systems (mock), ¶ 4: A." in lines
    assert (
        "- MOCK-105, Brennivar Medical (mock), ¶ 5: B. "
        "[Added through the knowledge graph. Cited by MOCK-106. Cited for prejudice.]"
    ) in lines


@pytest.mark.parametrize(
    ("question", "workflow"),
    [
        ("What factors make discussions unequal?", "grounded_answer"),
        ("Did the agency in fact hold unequal discussions?", "grounded_answer"),
        ("How should an agency compare past performance?", "grounded_answer"),
        ("Which method of evaluation is reasonable?", "grounded_answer"),
        ("Which party protested in Brennivar?", "grounded_answer"),
        ("What facts are approved?", "fact_constrained_review"),
        ("Which parties are in Harquinda?", "fact_constrained_review"),
        ("Compare Qdrant and pgvector on price realism", "search_comparison"),
    ],
)
def test_routing_uses_whole_words_and_scope(question: str, workflow: str) -> None:
    assert route_question(question).workflow == workflow


def test_documented_routing_limitations_are_accurate() -> None:
    """The limitations shown in the application and the README describe this behavior.
    If routing improves, update both and this test."""
    assert any("whole-word rules" in item for item in LIMITATIONS)
    # Two decisions named: neither is chosen.
    assert route_question("What did Fendaro and Brennivar argue?").document is None
    assert route_question("Which parties were in Fendaro and Brennivar?").document is None
    # A decision described by topic is recognized in a question about parties, but not otherwise.
    assert route_question("Who were the parties in the key personnel case?").document is not None
    assert route_question("Tell me about the key personnel case").document is None
    # A routing word used in another sense.
    assert route_question("Which offerors did the agency search for?").workflow == "search_comparison"


def test_comparison_subject_drops_the_comparison_words() -> None:
    assert comparison_subject("Compare Qdrant and pgvector on price realism?") == "price realism"
    assert comparison_subject('Which search handles "late proposal" best?') == "late proposal"


@pytest.mark.parametrize(
    ("question", "document_id"),
    [
        ("Which parties were involved in the Science Agency protest?", "mock-pinovar"),
        ("What relief did the Mock Health Agency recommend?", "mock-brennivar"),
        ("Who were the parties in the key personnel case?", "mock-pinovar"),
        ("What facts did MOCK-103 turn on?", "mock-cindralux"),
        ("What happened to Fendaro?", "mock-fendaro"),
    ],
)
def test_question_about_another_decision_is_answered_from_that_decision(
    question: str, document_id: str
) -> None:
    routed = route_question(question)
    assert routed.workflow == "grounded_answer"
    assert routed.document and routed.document.id == document_id
