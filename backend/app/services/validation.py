"""Rule-based checks that an approved fact still says what its cited passage says.

These checks compare wording, numbers, names, and negation. They do not understand
language, so they are deliberately conservative: an edit they cannot tie back to the
record is reported, and analysis that depends on it is withheld.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from app.corpus.mock import FACT_ITEMS, get_document
from app.models import FactItem

_TIME = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*([ap])\.?\s*m\b\.?", re.IGNORECASE)
_NUMBER = re.compile(r"\d+(?:[:.,]\d+)*")
_WORD = re.compile(r"[A-Za-z]+(?:'[a-z]+)?")
_NEGATION = re.compile(
    r"\b(?:not|no|never|neither|nor|none|without|cannot|fail(?:s|ed)?|den(?:y|ies|ied)|incomplete|"
    r"ineligible|undisputed)\b|n't\b",
    re.IGNORECASE,
)
_STOPWORDS = frozenset(
    "a an and are as at be been but by did does for from had has have in into is it "
    "its of on or otherwise so than that the their then there this to was were "
    "which while who with would".split()
)
# Words that make a statement a claim, a doubt, or a limit. Without them it reads as settled fact.
_QUALIFIERS = ("asserts", "claims", "requests", "position", "according", "disputed", "whether", "if", "only")

ORIGINAL_STATEMENTS = {item.id: item.statement for item in FACT_ITEMS}


def _normalize(text: str) -> str:
    return " ".join(text.replace("\u2019", "'").split())


def times_in(text: str) -> list[int]:
    """Clock times in minutes after midnight, in the order they appear."""
    times: list[int] = []
    for hour, minute, half in _TIME.findall(text):
        value = int(hour) % 12 * 60 + int(minute or 0)
        times.append(value + (720 if half.lower() == "p" else 0))
    return times


def _clock(minutes: int) -> str:
    hour, minute = divmod(minutes, 60)
    return f"{(hour - 1) % 12 + 1}:{minute:02d} {'p.m.' if hour >= 12 else 'a.m.'}"


def _numbers(text: str) -> set[str]:
    return set(_NUMBER.findall(_TIME.sub(" ", text)))


def _words(text: str) -> list[str]:
    return [word.removesuffix("'s") for word in _WORD.findall(_TIME.sub(" ", text))]


def _stem(word: str) -> str:
    lowered = word.lower()
    for suffix in ("ing", "ed", "es", "s"):
        if lowered.endswith(suffix) and len(lowered) - len(suffix) >= 4:
            return lowered[: -len(suffix)]
    return lowered


def _names(text: str, lowercase_vocabulary: set[str]) -> set[str]:
    return {
        word
        for word in _words(text)
        if word[0].isupper()
        and word.lower() not in _STOPWORDS
        and word.lower() not in lowercase_vocabulary
    }


def _content(text: str) -> list[str]:
    return [_stem(word) for word in _words(text) if word.lower() not in _STOPWORDS]


def _in_order(shorter: list[str], longer: list[str]) -> bool:
    remaining = iter(longer)
    return all(word in remaining for word in shorter)


def _source_text(item: FactItem) -> str:
    document_id = item.source_chunk_ids[0].rsplit("-c", 1)[0] if item.source_chunk_ids else ""
    document = get_document(document_id)
    if document is None:
        return ""
    return " ".join(chunk.text for chunk in document.chunks if chunk.id in item.source_chunk_ids)


def statement_issues(item: FactItem) -> list[str]:
    """Reasons the current wording cannot be tied to the verified record. Empty means it can."""
    original = _normalize(ORIGINAL_STATEMENTS.get(item.id, ""))
    current = _normalize(item.statement)
    if current.casefold() == original.casefold():
        return []
    if not original:
        return ["This fact has no verified statement to compare against."]

    source = _normalize(_source_text(item))
    issues: list[str] = []

    original_times, current_times = times_in(original), times_in(current)
    if sorted(original_times) != sorted(current_times):
        before = ", ".join(_clock(value) for value in original_times) or "no time"
        after = ", ".join(_clock(value) for value in current_times) or "no time"
        issues.append(f"The time changed from {before} to {after}; the cited passage does not say that.")
    if _numbers(original) != _numbers(current):
        issues.append("A date or number differs from the cited passage.")

    reference = f"{original} {source}"
    lowercase = {word for word in _words(reference) if word.islower()}
    added_names = _names(current, lowercase) - _names(original, lowercase)
    if added_names:
        issues.append("It names someone or something new: " + ", ".join(sorted(added_names)) + ".")

    if len(_NEGATION.findall(original)) != len(_NEGATION.findall(current)):
        issues.append("It adds or removes a negative, which can reverse the meaning.")

    known = {_stem(word) for word in _words(reference)}
    new_words = sorted(
        {
            word.lower()
            for word in _words(current)
            if word.lower() not in _STOPWORDS
            and word not in added_names
            and _stem(word) not in known
            and not _NEGATION.fullmatch(word)
        }
    )
    if new_words:
        issues.append("It uses words that are not in the cited passage: " + ", ".join(new_words) + ".")

    stored, edited = _content(original), _content(current)
    dropped = [word for word in _QUALIFIERS if _stem(word) in stored and _stem(word) not in edited]
    if dropped:
        issues.append(f"It leaves out \"{', '.join(dropped)}\", so it says more than the record does.")
    if not _in_order([word for word in edited if word in stored], stored):
        issues.append("It puts the record's words in a different order, which can change who did what.")
    return issues


def _only_time(facts: dict[str, FactItem], fact_id: str) -> int | None:
    item = facts.get(fact_id)
    times = times_in(item.statement) if item else []
    return times[0] if len(times) == 1 else None


def _mentions(facts: dict[str, FactItem], fact_id: str, *terms: str) -> bool:
    item = facts.get(fact_id)
    lowered = item.statement.lower() if item else ""
    return all(re.search(rf"\b{term}", lowered) for term in terms)


def _receipt_is_late(facts: dict[str, FactItem]) -> str | None:
    deadline, receipt = _only_time(facts, "F-deadline"), _only_time(facts, "F-agency-clock")
    if deadline is None or receipt is None:
        return "The deadline and the receipt time must each state one clock time."
    if receipt <= deadline:
        return f"Receipt at {_clock(receipt)} is not after the {_clock(deadline)} deadline."
    return None


def _sent_before_deadline(facts: dict[str, FactItem]) -> str | None:
    deadline, sent = _only_time(facts, "F-deadline"), _only_time(facts, "F-protester-clock")
    if deadline is None or sent is None:
        return "The deadline and the transmission time must each state one clock time."
    if sent >= deadline:
        return f"Transmission at {_clock(sent)} is not before the {_clock(deadline)} deadline."
    return None


def _delay_is_open(facts: dict[str, FactItem]) -> str | None:
    if _mentions(facts, "F-clock-sync", "delay", "disputed"):
        return None
    return "The record no longer says that agency mailbox delay is in dispute."


def _agency_clock_controls(facts: dict[str, FactItem]) -> str | None:
    if _mentions(facts, "F-deadline", "server clock", "control"):
        return None
    return "The record no longer says that the agency server clock controls."


def _proposal_was_complete(facts: dict[str, FactItem]) -> str | None:
    if _mentions(facts, "F-complete", "complete", "eligible"):
        return None
    return "The record no longer says that the proposal was complete and eligible for evaluation."


def _another_firm_won(facts: dict[str, FactItem]) -> str | None:
    if _mentions(facts, "F-party-awardee", "tarquell", "award"):
        return None
    return "The record no longer says that Tarquell received the award."


Premise = Callable[[dict[str, FactItem]], str | None]

# What each conclusion assumes about the content of its facts, not just their approval.
PREMISES: dict[str, list[Premise]] = {
    "C-timely-if-agency-delay": [_sent_before_deadline, _receipt_is_late, _delay_is_open],
    "C-prejudice": [_proposal_was_complete, _another_firm_won],
    "C-clock-controls": [_agency_clock_controls, _receipt_is_late],
}


def failed_premises(conclusion_id: str, facts: dict[str, FactItem]) -> list[str]:
    results = (premise(facts) for premise in PREMISES.get(conclusion_id, []))
    return [reason for reason in results if reason]
