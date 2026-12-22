from copy import deepcopy

import pytest

from app.corpus.mock import FACT_ITEMS
from app.models import FactItem
from app.services.facts import conclusions_for
from app.services.validation import statement_issues, times_in


def approved_with(fact_id: str, statement: str) -> list[FactItem]:
    items = deepcopy(FACT_ITEMS)
    for item in items:
        item.approval = "approved"
        if item.id == fact_id:
            item.statement = statement
    return items


def test_times() -> None:
    assert times_in("due 2:00 p.m., sent 1:58 PM, logged 2 a.m. and 12:05 a.m.") == [840, 838, 120, 5]


def test_original_statements_have_no_issues() -> None:
    assert all(statement_issues(item) == [] for item in FACT_ITEMS)


@pytest.mark.parametrize(
    ("fact_id", "statement", "conclusion_id"),
    [
        ("F-agency-clock", "The agency server recorded receipt at 1:50 p.m.", "C-clock-controls"),
        ("F-agency-clock", "The agency server recorded receipt at 2:04 a.m.", "C-clock-controls"),
        ("F-agency-clock", "The agency server recorded receipt at 2:30 p.m.", "C-clock-controls"),
        ("F-deadline", "The solicitation deadline was 2:00 p.m. Eastern Time on 15 March 2024, and the agency email server clock would control timeliness.", "C-clock-controls"),
        ("F-deadline", "The solicitation deadline was 2:00 p.m. Eastern Time on 14 March 2024.", "C-clock-controls"),
        ("F-deadline", "The solicitation deadline was 2:00 p.m. Eastern Time on 14 March 2024, and the agency email server clock would not control timeliness.", "C-clock-controls"),
        ("F-protester-clock", "Harquinda transmitted the proposal before 2:00 p.m.", "C-timely-if-agency-delay"),
        ("F-clock-sync", "The agency server clock was synchronized, and no agency mailbox delay caused the recorded lateness.", "C-timely-if-agency-delay"),
        ("F-complete", "Harquinda's proposal was incomplete and would not have been eligible for evaluation.", "C-prejudice"),
        ("F-complete", "Harquinda's proposal was hardly complete and barely eligible for evaluation.", "C-prejudice"),
        ("F-party-awardee", "Harquinda Systems received the award.", "C-prejudice"),
    ],
)  # fmt: skip
def test_approved_contradictions_do_not_support_conclusions(
    fact_id: str, statement: str, conclusion_id: str
) -> None:
    items = approved_with(fact_id, statement)
    conclusion = next(item for item in conclusions_for(items) if item.id == conclusion_id)
    assert conclusion.supported is False
    assert conclusion.invalidation_reason


@pytest.mark.parametrize(
    ("fact_id", "statement"),
    [
        ("F-agency-clock", "The agency's server recorded receipt at 2:04 PM."),
        ("F-complete", "Harquinda's proposal was complete and eligible for evaluation."),
    ],
)
def test_harmless_rewording_keeps_support(fact_id: str, statement: str) -> None:
    supported = {item.id: item.supported for item in conclusions_for(approved_with(fact_id, statement))}
    assert supported["C-clock-controls"] and supported["C-prejudice"]


@pytest.mark.parametrize(
    ("fact_id", "statement"),
    [
        ("F-relief", "The Maritime Agency requests that Harquinda accept its proposal for evaluation and reconsider the award."),
        ("F-claim", "Harquinda unreasonably claims the Maritime Agency rejected a late proposal that was only of the agency receiving system."),
        ("F-claim", "The Maritime Agency unreasonably rejected a proposal that was late only because of the agency receiving system."),
        ("F-protester-clock", "Harquinda transmitted the proposal at 1:58 p.m."),
        ("F-argument", "Agency receipt delay caused the recorded lateness, rejection denied Harquinda a fair chance of award."),
    ],
)  # fmt: skip
def test_swapped_parties_and_dropped_doubt_are_reported(fact_id: str, statement: str) -> None:
    item = next(item for item in approved_with(fact_id, statement) if item.id == fact_id)
    assert statement_issues(item)
