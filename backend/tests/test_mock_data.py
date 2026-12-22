"""The collection must be invented from end to end, and consistent with itself."""

import re

from app.corpus.mock import FACT_ITEMS, GOLD_QUERIES, MOCK_DOCUMENTS

# Real agencies, regulations, and reporters that must never appear in the mock collection.
REAL_NAMES = re.compile(
    r"\b(?:FAR|DFARS|GAO|GSA|DHS|DOE|DOD|NIH|SBA|NAICS|VA|U\.S\.|C\.F\.R\.|CFR|Army|Navy|Air Force|"
    r"Homeland Security|Veterans Affairs|Corps of Engineers|Comptroller General|B-\d{5,})\b"
)


def test_every_decision_is_labeled_mock() -> None:
    assert len(MOCK_DOCUMENTS) == 8
    for document in MOCK_DOCUMENTS:
        assert document.docket.startswith("MOCK-")
        assert document.citation.endswith("(mock)")
        assert document.agency.startswith("Mock ")
        assert all(rule.startswith("Mock Rule ") for rule in document.statutes)
        assert document.provenance.mock


def test_no_real_agency_or_regulation_is_named() -> None:
    for document in MOCK_DOCUMENTS:
        assert REAL_NAMES.findall(document.model_dump_json()) == []
    for item in [*FACT_ITEMS, *GOLD_QUERIES]:
        assert REAL_NAMES.findall(item.model_dump_json()) == []


def test_citations_exist_and_point_to_earlier_decisions() -> None:
    by_docket = {document.docket: document for document in MOCK_DOCUMENTS}
    rules = {rule for document in MOCK_DOCUMENTS for rule in document.statutes}
    for document in MOCK_DOCUMENTS:
        for citation in document.citations:
            if citation.to_citation.startswith("Mock Rule"):
                assert citation.to_citation in rules
            else:
                assert by_docket[citation.to_citation].decision_date < document.decision_date


def test_facts_and_questions_refer_to_real_passages() -> None:
    passages = {chunk.id for document in MOCK_DOCUMENTS for chunk in document.chunks}
    for item in FACT_ITEMS:
        assert set(item.source_chunk_ids) <= passages
    for question in GOLD_QUERIES:
        assert set(question.relevant_chunk_ids) <= set(question.graded) <= passages
