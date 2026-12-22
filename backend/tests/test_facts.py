from copy import deepcopy

from app.corpus.mock import FACT_DOCUMENT_ID, FACT_ITEMS, MOCK_DOCUMENTS, get_document
from app.services.facts import conclusions_for


def test_unapproved_record_blocks_conclusions() -> None:
    conclusions = conclusions_for(deepcopy(FACT_ITEMS))
    assert all(not item.supported for item in conclusions)


def test_approved_record_supports_fact_based_conclusions_and_flags_inference() -> None:
    items = deepcopy(FACT_ITEMS)
    for item in items:
        item.approval = "approved"
    conclusions = {item.id: item for item in conclusions_for(items)}
    assert conclusions["C-prejudice"].supported is True
    assert conclusions["C-unsupported-intent"].supported is False
    assert conclusions["C-unsupported-intent"].invalidation_reason is not None


def test_changed_clock_fact_invalidates_dependent_conclusion() -> None:
    items = deepcopy(FACT_ITEMS)
    for item in items:
        item.approval = "approved"
    for item in items:
        if item.id == "F-protester-clock":
            item.statement = "Harquinda transmitted the proposal at 2:10 p.m."
    for item in items:
        if item.id == "F-protester-clock":
            item.approval = "revised"
    conclusions = {item.id: item for item in conclusions_for(items)}
    assert conclusions["C-timely-if-agency-delay"].supported is False
    assert "changed" in (conclusions["C-timely-if-agency-delay"].invalidation_reason or "")
    assert conclusions["C-prejudice"].supported is True


def test_every_authority_exists_and_none_is_the_decision_under_review() -> None:
    """Regression: a conclusion about MOCK-106 listed MOCK-106 itself as its authority."""
    under_review = get_document(FACT_DOCUMENT_ID)
    assert under_review is not None
    other_dockets = {doc.docket for doc in MOCK_DOCUMENTS if doc.id != FACT_DOCUMENT_ID}
    # A decision it relies on must be one the decision under review actually cites.
    cited = {citation.to_citation for citation in under_review.citations}
    for conclusion in conclusions_for(deepcopy(FACT_ITEMS)):
        for authority in conclusion.depends_on_authority_ids:
            assert authority != under_review.docket, conclusion.id
            if authority in other_dockets:
                assert authority in cited, (conclusion.id, authority)
            else:
                assert authority in under_review.statutes, (conclusion.id, authority)


def test_rejected_fact_is_named_as_the_reason() -> None:
    items = deepcopy(FACT_ITEMS)
    for item in items:
        item.approval = "rejected" if item.id == "F-complete" else "approved"
    reason = {item.id: item.invalidation_reason for item in conclusions_for(items)}["C-prejudice"]
    assert reason == "The attorney rejected a fact this needs: Proposal completeness."
