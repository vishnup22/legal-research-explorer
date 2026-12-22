from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

from app.corpus.mock import FACT_DOCUMENT_ID, FACT_ITEMS, get_document
from app.models import ApprovalState, Conclusion, FactItem, FactRecord
from app.services.validation import ORIGINAL_STATEMENTS, failed_premises, statement_issues
from app.stores.postgres import PostgresStore

CASE_ID = "harquinda-fact-review"
TABLE = "fact_records"


class RecordFrozenError(Exception):
    """The record is frozen. It must be reopened before anything can change."""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def conclusions_for(items: list[FactItem]) -> list[Conclusion]:
    by_id = {item.id: item for item in items}
    conclusions = [
        Conclusion(
            id="C-timely-if-agency-delay",
            statement=(
                "If Harquinda transmitted before 2:00 p.m. and agency receipt delay caused "
                "the 2:04 p.m. timestamp, rejection of the proposal is vulnerable."
            ),
            depends_on_fact_ids=["F-deadline", "F-protester-clock", "F-agency-clock", "F-clock-sync"],
            # Not MOCK-106: that is the decision under review, so it cannot support itself.
            depends_on_authority_ids=["Mock Rule 3.1"],
            kind="legal_analysis",
            supported=False,
        ),
        Conclusion(
            id="C-prejudice",
            statement=(
                "Harquinda had a substantial chance of award if the otherwise complete "
                "proposal had been evaluated."
            ),
            depends_on_fact_ids=["F-complete", "F-party-awardee"],
            depends_on_authority_ids=["MOCK-105"],
            kind="legal_analysis",
            supported=False,
        ),
        Conclusion(
            id="C-clock-controls",
            statement=(
                "The Maritime Agency can defend rejection if the solicitation made the agency "
                "server clock controlling and receipt after 2:00 p.m. is undisputed."
            ),
            depends_on_fact_ids=["F-deadline", "F-agency-clock"],
            depends_on_authority_ids=["Mock Rule 3.1"],
            kind="legal_analysis",
            supported=False,
        ),
        Conclusion(
            id="C-unsupported-intent",
            statement="The contracting officer intended to exclude Harquinda.",
            depends_on_fact_ids=["F-intent"],
            depends_on_authority_ids=[],
            kind="inference",
            supported=False,
        ),
    ]
    for conclusion in conclusions:
        conclusion.invalidation_reason = _reason_withheld(conclusion, by_id)
        conclusion.supported = conclusion.invalidation_reason is None
    return conclusions


def _reason_withheld(conclusion: Conclusion, by_id: dict[str, FactItem]) -> str | None:
    facts = [by_id[fact_id] for fact_id in conclusion.depends_on_fact_ids if fact_id in by_id]
    if len(facts) < len(conclusion.depends_on_fact_ids):
        return "No fact in the record supports this, so it is never offered as a conclusion."
    for approval, reason in (
        ("rejected", "The attorney rejected a fact this needs"),
        ("revised", "A fact this needs was changed and is not yet approved"),
        ("pending", "Waiting for approval of"),
    ):
        if labels := [fact.label for fact in facts if fact.approval == approval]:
            return f"{reason}: {', '.join(labels)}."
    # Approval alone is not enough: the approved words must match the cited record and
    # still say what this conclusion assumes.
    problems = failed_premises(conclusion.id, by_id) + [
        f"{fact.label}: {issue}" for fact in facts for issue in statement_issues(fact)
    ]
    return "The approved facts do not support this. " + " ".join(problems) if problems else None


def _refresh(record: FactRecord) -> None:
    for item in record.items:
        item.validation_issues = statement_issues(item)
    record.conclusions = conclusions_for(record.items)


def _fresh_record() -> FactRecord:
    document = get_document(FACT_DOCUMENT_ID)
    if document is None:
        raise RuntimeError("The decision for fact review is missing")
    return FactRecord(
        case_id=CASE_ID,
        document_id=document.id,
        citation=document.citation,
        items=deepcopy(FACT_ITEMS),
        conclusions=conclusions_for(FACT_ITEMS),
    )


def _copy_key(kind: str) -> str:
    return f"{CASE_ID}@{kind}@{datetime.now(UTC):%Y%m%dT%H%M%S%f}"


def _has_work(record: FactRecord) -> bool:
    return any(
        item.approval != "pending" or item.statement != ORIGINAL_STATEMENTS[item.id]
        for item in record.items
    )


class FactService:
    def __init__(self, postgres: PostgresStore) -> None:
        self.postgres = postgres

    def current(self) -> FactRecord:
        stored = self.postgres.load_json(TABLE, CASE_ID)
        if stored is None:
            self.postgres.insert_json(TABLE, CASE_ID, _fresh_record().model_dump())
            stored = self.postgres.load_json(TABLE, CASE_ID)
        record = FactRecord.model_validate(stored)
        _refresh(record)
        return record

    def _change(
        self, change: Callable[[FactRecord], tuple[FactRecord, dict[str, FactRecord]]]
    ) -> FactRecord:
        """Apply one change under a lock. change returns the new record and any copies to keep."""
        self.current()  # Make sure there is a record to lock.
        with self.postgres.edit_json(TABLE, CASE_ID) as edit:
            stored = FactRecord.model_validate(edit.payload)
            _refresh(stored)
            record, copies = change(stored)
            _refresh(record)
            edit.payload = record.model_dump()
            edit.copies = {_copy_key(kind): copy.model_dump() for kind, copy in copies.items()}
        return record

    def review_item(
        self, item_id: str, approval: ApprovalState, statement: str | None, reviewer: str
    ) -> FactRecord:
        def change(record: FactRecord) -> tuple[FactRecord, dict[str, FactRecord]]:
            if record.frozen:
                raise RecordFrozenError
            item = next((item for item in record.items if item.id == item_id), None)
            if item is None:
                raise LookupError(item_id)
            item.approval = approval
            item.statement = statement or item.statement
            item.reviewed_by, item.reviewed_at = reviewer, now()
            return record, {}

        return self._change(change)

    def freeze(self, reviewer: str) -> FactRecord:
        """Lock the record and keep a permanent copy of it."""

        def change(record: FactRecord) -> tuple[FactRecord, dict[str, FactRecord]]:
            if record.frozen:
                raise RecordFrozenError
            if any(item.approval not in {"approved", "rejected"} for item in record.items):
                raise ValueError("Approve or reject every fact before you freeze the record.")
            record.frozen, record.frozen_by, record.frozen_at = True, reviewer, now()
            return record, {"frozen": record}

        return self._change(change)

    def reopen(self, reviewer: str) -> FactRecord:
        """Unlock a frozen record. Its frozen copy stays in the history unchanged."""

        def change(record: FactRecord) -> tuple[FactRecord, dict[str, FactRecord]]:
            if not record.frozen:
                return record, {}  # Nothing to reopen, so nothing to record.
            record.frozen, record.frozen_by, record.frozen_at = False, None, None
            record.reopened_by, record.reopened_at = reviewer, now()
            return record, {}

        return self._change(change)

    def start_new_review(self) -> FactRecord:
        """Begin again from the original facts. Work on the current review is kept."""

        def change(record: FactRecord) -> tuple[FactRecord, dict[str, FactRecord]]:
            # A frozen record already has its copy.
            keep = _has_work(record) and not record.frozen
            return _fresh_record(), {"closed": record} if keep else {}

        return self._change(change)

    def history(self) -> list[dict[str, Any]]:
        """Permanent copies, newest first: frozen records, and reviews closed by a new one."""
        rows = []
        for row in self.postgres.list_fact_records(f"{CASE_ID}@"):
            _, kind, stamp = str(row["case_id"]).split("@")
            items = row["payload"]["items"]
            saved_at = datetime.strptime(stamp, "%Y%m%dT%H%M%S%f").replace(tzinfo=UTC)
            rows.append(
                {
                    "id": row["case_id"],
                    "kind": kind,
                    "saved_at": saved_at.isoformat(),
                    "reviewers": sorted({i["reviewed_by"] for i in items if i["reviewed_by"]}),
                    "approved": sum(item["approval"] == "approved" for item in items),
                    "rejected": sum(item["approval"] == "rejected" for item in items),
                    "total": len(items),
                }
            )
        return rows

    def saved_copy(self, copy_id: str) -> dict[str, Any] | None:
        """A copy exactly as it was saved, with the conclusions it had then."""
        if not copy_id.startswith(f"{CASE_ID}@"):
            return None
        return self.postgres.load_json(TABLE, copy_id)
