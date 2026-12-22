from __future__ import annotations

import re
import uuid
from typing import Any, NamedTuple

from app.corpus.mock import FACT_DOCUMENT_ID, MOCK_DOCUMENTS
from app.models import LegalDocument, PipelineRun, SearchFilters, StageRecord, WorkflowName
from app.services.facts import FactService
from app.services.resources import Timer
from app.services.search import SearchService
from app.stores.postgres import PostgresStore

DISTINCTIONS = {
    "retrieval": "Retrieval finds passages that may help answer the question. It does not decide the legal issue.",
    "routing": "Routing chooses which workflow should run: answer from passages, compare search methods, or answer from approved facts.",
    "orchestration": "Orchestration is the order of the steps. Each workflow runs its own steps, checks its citations, and then stops for attorney review.",
    "vector_embeddings": "An embedding turns text into a list of numbers. Similar numbers suggest related wording. It is not a legal conclusion.",
    "knowledge_graph": "A knowledge graph records how decisions, parties, issues, and rules connect. It can lead to a related decision that uses different words.",
}


class Routing(NamedTuple):
    workflow: WorkflowName
    reason: str
    # Set when the question is about one decision, so only its passages may be used.
    document: LegalDocument | None = None


_RETRIEVAL_TERMS = (
    r"search(?:es)?|retrieval|databases?|full[- ]text|vectors?|hybrid|"
    r"pgvector|postgres(?:ql)?|qdrant|neo4j|benchmarks?"
)
_COMPARISON = re.compile(
    r"\b(?:compar(?:e[sd]?|ing|ison)|versus|vs|benchmarks?|which|differ(?:s|ent|ence)?)\b",
    re.IGNORECASE,
)
_RETRIEVAL = re.compile(rf"\b(?:{_RETRIEVAL_TERMS})\b", re.IGNORECASE)
_FACT_REVIEW = re.compile(
    r"\b(?:facts?|factual|part(?:y|ies)|relief|approv(?:e[sd]?|al|ing))\b", re.IGNORECASE
)
_IN_FACT = re.compile(r"\b(?:in|as a matter of) fact\b", re.IGNORECASE)

# Words in a question that narrow a fact review to some categories. No match means all of them.
_FACT_FOCUS: list[tuple[re.Pattern[str], tuple[str, ...]]] = [
    (re.compile(r"\bpart(?:y|ies)\b", re.IGNORECASE), ("party",)),
    (re.compile(r"\brelief\b", re.IGNORECASE), ("requested_relief",)),
    (re.compile(r"\bdisputed\b", re.IGNORECASE), ("disputed_fact",)),
    (re.compile(r"\bevidence\b", re.IGNORECASE), ("supporting_evidence",)),
]


def _mentions(question: str, terms: list[str]) -> bool:
    return any(re.search(rf"\b{re.escape(term)}\b", question, re.IGNORECASE) for term in terms)


def decision_named(question: str) -> LegalDocument | None:
    """The one decision a question names by docket, company, or agency."""
    named = [
        document
        for document in MOCK_DOCUMENTS
        if _mentions(
            question,
            [
                document.docket,
                document.protester.split()[0],
                document.awardee.split()[0],
                document.agency.removeprefix("Mock "),
            ],
        )
    ]
    return named[0] if len(named) == 1 else None


def decision_described(question: str) -> LegalDocument | None:
    """The one decision whose issues or topic a question mentions, as in "the key personnel case"."""
    described = [
        document
        for document in MOCK_DOCUMENTS
        if _mentions(question, [*document.issues, document.title.split(" — ")[1]])
    ]
    return described[0] if len(described) == 1 else None


def route_question(question: str) -> Routing:
    if _COMPARISON.search(question) and _RETRIEVAL.search(question):
        return Routing(
            "search_comparison",
            "The question asks to compare search methods, so all five run side by side.",
        )
    named = decision_named(question)
    if _FACT_REVIEW.search(_IN_FACT.sub(" ", question)):
        document = named or decision_described(question)
        if document is None or document.id == FACT_DOCUMENT_ID:
            return Routing(
                "fact_constrained_review",
                "The question asks about parties, facts, relief, or approval, so the answer comes "
                "from the facts an attorney approved instead of from search.",
            )
        return Routing(
            "grounded_answer",
            f"The question is about {document.citation}, which has no approved facts, so the "
            "answer uses the passages of that decision.",
            document,
        )
    if named:
        return Routing(
            "grounded_answer",
            f"The question names {named.citation}, so the answer uses the passages of that decision.",
            named,
        )
    return Routing(
        "grounded_answer",
        "The answer is drafted from the passages that best match the question. Up to 2 of them "
        "may instead be reached through the knowledge graph, and the answer marks those.",
    )


def comparison_subject(question: str) -> str:
    """The legal topic to search for, without the words about comparing search methods."""
    quoted = re.search(r"[\"\u201c]([^\"\u201d]{3,})[\"\u201d]", question)
    if quoted:
        return quoted.group(1).strip()
    topic = re.search(r"\b(?:for|on|about|regarding)\s+(.{3,})$", question, re.IGNORECASE)
    return (topic.group(1) if topic else question).strip(" ?.")


NO_MATCH = (
    "No answer. This collection has no passage that matches the question. It covers 8 mock bid "
    "protests about late proposals, discussions, evaluations, pricing, conflicts of interest, key "
    "personnel, and small business awards."
)


def _cited_line(passage: dict[str, Any]) -> str:
    """One passage with its paragraph, and why it is there if the knowledge graph added it."""
    paragraph = re.search(r"-c(\d+)$", str(passage.get("chunk_id", "")))
    where = f", ¶ {paragraph.group(1)}" if paragraph else ""
    line = f"- {passage['citation']}{where}: {passage['passage']}"
    if passage.get("graph_reason"):
        line += f" [Added through the knowledge graph. {passage['graph_reason']}]"
    return line


def draft_answer(
    context_passages: list[dict[str, Any]], document: LegalDocument | None = None
) -> dict[str, Any]:
    """Fill a template with whole passages. Nothing is written that is not in the collection."""
    if not context_passages:
        return {"method": "template, no AI model", "answer": NO_MATCH, "citations": []}
    lines = ["Mock draft, assembled from stored passages. No AI model wrote it."]
    if document:
        lines.append(
            f"{document.citation}: {document.protester} protested an award by the "
            f"{document.agency} to {document.awardee}. The protest was {document.outcome}."
        )
    lines += [_cited_line(passage) for passage in context_passages]
    lines.append("An attorney must review the cited passages before any use.")
    return {
        "method": "template, no AI model",
        "answer": "\n".join(lines),
        "citations": list(dict.fromkeys(str(passage["citation"]) for passage in context_passages)),
    }


# A workflow returns its draft answer, the decisions it cites, and its verification result.
Draft = tuple[str, list[str], dict[str, Any]]


class PipelineService:
    def __init__(self, search: SearchService, postgres: PostgresStore, facts: FactService) -> None:
        self.search = search
        self.postgres = postgres
        self.facts = facts

    def run(self, question: str, top_k: int) -> PipelineRun:
        stages: list[StageRecord] = []

        timer = Timer()
        routing = route_question(question)
        stages.append(
            StageRecord(
                stage_id="routing",
                title="Choose the workflow",
                explanation=DISTINCTIONS["routing"],
                inputs={"question": question},
                outputs={"workflow": routing.workflow.replace("_", " "), "reason": routing.reason},
                latency_ms=timer.ms(),
            )
        )

        workflow = routing.workflow
        filters = SearchFilters(document_id=routing.document.id if routing.document else None)
        if workflow == "fact_constrained_review":
            answer, citations, verification = self._fact_review(question, stages)
        elif workflow == "search_comparison":
            answer, citations, verification = self._comparison(question, filters, top_k, stages)
        else:
            answer, citations, verification = self._grounded(
                question, routing.document, filters, top_k, stages
            )

        stages.append(
            StageRecord(
                stage_id="review",
                title="Attorney review",
                explanation="The workflow stops for attorney review. No filing, advice, or external action is taken.",
                inputs={"run_ready_for_review": True},
                outputs={"status": "awaiting_attorney_review"},
                latency_ms=0.0,
            )
        )

        run = PipelineRun(
            run_id=str(uuid.uuid4()),
            question=question,
            workflow=workflow,
            stages=stages,
            answer=answer,
            citations=citations,
            verification=verification,
            attorney_review_status="awaiting_attorney_review",
            distinguishes=DISTINCTIONS,
        )
        self.postgres.insert_json("pipeline_runs", run.run_id, run.model_dump())
        return run

    def _embed_stage(self, question: str, stages: list[StageRecord]) -> None:
        timer = Timer()
        embedding = self.search.embedder.embed(question)
        stages.append(
            StageRecord(
                stage_id="embedding",
                title="Turn the question into numbers",
                explanation=DISTINCTIONS["vector_embeddings"],
                inputs={"question": question},
                outputs={
                    "how": self.search.embedder.explain(),
                    "length_of_list": len(embedding),
                    "first_8_numbers": embedding[:8],
                },
                latency_ms=timer.ms(),
            )
        )

    def _grounded(
        self,
        question: str,
        document: LegalDocument | None,
        filters: SearchFilters,
        top_k: int,
        stages: list[StageRecord],
    ) -> Draft:
        self._embed_stage(question, stages)

        timer = Timer()
        # A decision named in the question is on topic whatever the other words are.
        on_topic = document is not None or self.search.on_topic(question)
        retrieved = self.search.run_method("hybrid", question, filters, top_k).hits if on_topic else []
        stages.append(
            StageRecord(
                stage_id="retrieval",
                title="Search the passages",
                explanation=DISTINCTIONS["retrieval"],
                inputs={"question": question, "only_in": document.citation if document else "all decisions"},
                outputs={
                    "question_matches_collection": on_topic,
                    "passages_found": [hit.model_dump() for hit in retrieved],
                },
                latency_ms=timer.ms(),
            )
        )

        timer = Timer()
        expanded = (
            self.search.run_method("hybrid_graph", question, filters, top_k).hits if on_topic else []
        )
        added = [
            hit.model_dump()
            for hit in expanded
            if hit.chunk_id not in {item.chunk_id for item in retrieved}
        ]
        stages.append(
            StageRecord(
                stage_id="graph",
                title="Follow citations and issues",
                explanation=DISTINCTIONS["knowledge_graph"],
                inputs={"starting_decisions": list(dict.fromkeys(hit.citation for hit in retrieved))},
                outputs={"passages_added": added},
                latency_ms=timer.ms(),
            )
        )

        timer = Timer()
        context = [
            hit.model_dump(include={"chunk_id", "citation", "passage", "rank", "graph_reason"})
            for hit in expanded
        ]
        stages.append(
            StageRecord(
                stage_id="context",
                title="Select the passages",
                explanation="These are the only passages the draft may use, best match first, each with its citation.",
                inputs={"passages_considered": len(retrieved) + len(added)},
                outputs={"passages_selected": context},
                latency_ms=timer.ms(),
            )
        )

        timer = Timer()
        draft = draft_answer(context, document)
        stages.append(
            StageRecord(
                stage_id="inference",
                title="Draft the answer",
                explanation="This demonstration fills a template with the selected passages. A production system would ask an AI model to write from the same passages.",
                inputs={"question": question, "passages": len(context)},
                outputs={"method": draft["method"], "decisions_cited": draft["citations"]},
                latency_ms=timer.ms(),
            )
        )

        timer = Timer()
        context_citations = {item["citation"] for item in context}
        unsupported = [cite for cite in draft["citations"] if cite not in context_citations]
        verification = {
            "all_citations_in_context": len(unsupported) == 0,
            "unsupported_citations": unsupported,
            "passages_used": len(context),
        }
        stages.append(
            StageRecord(
                stage_id="verification",
                title="Check the citations",
                explanation="This checks that every decision the draft cites is among the selected passages. It does not replace attorney judgment.",
                inputs={"decisions_cited": draft["citations"]},
                outputs=verification,
                latency_ms=timer.ms(),
            )
        )
        return str(draft["answer"]), list(draft["citations"]), verification

    def _comparison(
        self, question: str, filters: SearchFilters, top_k: int, stages: list[StageRecord]
    ) -> Draft:
        subject = comparison_subject(question)
        self._embed_stage(subject, stages)

        timer = Timer()
        comparison = self.search.compare(subject, filters, top_k)
        stages.append(
            StageRecord(
                stage_id="comparison",
                title="Run all five searches",
                explanation="The same topic is sent to all five retrieval methods with the same filters and result limit.",
                inputs={"topic": subject, "results_per_method": top_k},
                outputs={"methods": [result.model_dump() for result in comparison.methods]},
                latency_ms=timer.ms(),
            )
        )

        timer = Timer()
        found = [{hit.chunk_id for hit in result.hits} for result in comparison.methods]
        shared = set.intersection(*found)
        overlap = {
            "passages_found_by_every_method": len(shared),
            "passages_only_one_method_found": {
                result.label: len(result.unique_chunk_ids) for result in comparison.methods
            },
        }
        stages.append(
            StageRecord(
                stage_id="overlap",
                title="Compare the results",
                explanation="Passages every method found are separated from passages only one method found. Agreement is not proof of relevance.",
                inputs={"methods": [result.label for result in comparison.methods]},
                outputs=overlap,
                latency_ms=timer.ms(),
            )
        )

        if not comparison.on_topic:
            answer = (
                "No comparison. Name a topic from the collection to search for, as in "
                '"Compare Qdrant and pgvector on price realism".'
            )
            return answer, [], {"question_matches_collection": False}
        lines = [
            "Mock comparison. These are search results, not a legal answer.",
            f"Topic searched: {subject}",
            f"Passages found by all five methods: {len(shared)}",
        ]
        citations: list[str] = []
        for result in comparison.methods:
            if not result.hits:
                lines.append(f"- {result.label}: no passages found.")
                continue
            top = result.hits[0]
            citations.append(top.citation)
            lines.append(
                f"- {result.label}: {len(result.hits)} passages in {result.latency_ms} ms, "
                f"{len(result.unique_chunk_ids)} unique. First result: {top.citation}."
            )
        lines.append("One question does not show that any method is better. Search Accuracy measures them on 10 questions.")
        citations = list(dict.fromkeys(citations))

        timer = Timer()
        returned = {hit.citation for result in comparison.methods for hit in result.hits}
        unsupported = [citation for citation in citations if citation not in returned]
        verification = {
            "all_citations_in_results": not unsupported,
            "unsupported_citations": unsupported,
            "methods_run": len(comparison.methods),
            "every_method_within_limit": all(len(r.hits) <= top_k for r in comparison.methods),
        }
        stages.append(
            StageRecord(
                stage_id="verification",
                title="Check the citations",
                explanation="This checks that all five methods ran with the same limit and that every decision named in the summary was found.",
                inputs={"decisions_cited": citations},
                outputs=verification,
                latency_ms=timer.ms(),
            )
        )
        return "\n".join(lines), citations, verification

    def _fact_review(self, question: str, stages: list[StageRecord]) -> Draft:
        timer = Timer()
        record = self.facts.current()
        focus = {
            category
            for pattern, categories in _FACT_FOCUS
            if pattern.search(question)
            for category in categories
        }
        in_scope = [item for item in record.items if not focus or item.category in focus]
        stages.append(
            StageRecord(
                stage_id="fact_record",
                title="Read the fact record",
                explanation="This workflow reads the saved attorney fact record. It does not search for passages.",
                inputs={"decision": record.citation, "categories": sorted(focus) or "all"},
                outputs={
                    "record_frozen": record.frozen,
                    "facts_in_scope": [item.model_dump() for item in in_scope],
                },
                latency_ms=timer.ms(),
            )
        )

        timer = Timer()
        usable = [i for i in in_scope if i.approval == "approved" and not i.validation_issues]
        usable_ids = {item.id for item in usable}
        withheld = {
            item.label: item.validation_issues or [f"Review status is {item.approval}."]
            for item in in_scope
            if item.id not in usable_ids
        }
        stages.append(
            StageRecord(
                stage_id="fact_selection",
                title="Select the approved facts",
                explanation="Only facts that an attorney approved, and whose wording still matches the cited passage, may be used.",
                inputs={"facts_in_scope": [item.label for item in in_scope]},
                outputs={"used": [item.label for item in usable], "withheld": withheld},
                latency_ms=timer.ms(),
            )
        )

        timer = Timer()
        # A question about one category is answered from facts alone, without conclusions.
        conclusions = [] if focus else record.conclusions
        supported = [conclusion for conclusion in conclusions if conclusion.supported]
        lines = [
            "Mock draft, assembled from attorney-approved facts. No AI model wrote it.",
            f"The fact record covers one decision only: {record.citation}.",
        ]
        lines += [f"- {item.label} ({item.status}): {item.statement}" for item in usable]
        if withheld:
            lines.append(
                "Left out, because not approved or no longer matching the cited passage: "
                + ", ".join(withheld) + "."
            )
        if not usable:
            lines.append(
                "No answer yet. Approve these facts under Fact Review first."
            )
        if supported:
            lines.append("Conclusions the approved facts support:")
            lines += [f"- {conclusion.statement}" for conclusion in supported]
        lines.append("An attorney must review this before any use.")
        stages.append(
            StageRecord(
                stage_id="analysis",
                title="Apply the approved facts",
                explanation="Conclusions are stated only when every fact they depend on is approved and still says what the conclusion assumes.",
                inputs={"facts": [item.label for item in usable]},
                outputs={
                    "conclusions_supported": [conclusion.model_dump() for conclusion in supported],
                    "conclusions_withheld": [c.model_dump() for c in conclusions if not c.supported],
                },
                latency_ms=timer.ms(),
            )
        )

        timer = Timer()
        source_ids = sorted({chunk_id for item in usable for chunk_id in item.source_chunk_ids})
        stored_ids = {str(row["chunk_id"]) for row in self.postgres.get_chunks(source_ids)}
        missing = [chunk_id for chunk_id in source_ids if chunk_id not in stored_ids]
        citations = [record.citation] if usable else []
        verification = {
            # Without this, an answer that used no facts would still report every check as passed.
            "facts_used": len(usable),
            "all_facts_approved": all(item.approval == "approved" for item in usable),
            "all_sources_in_database": not missing,
            "missing_sources": missing,
            "conclusions_use_only_approved_facts": all(
                set(conclusion.depends_on_fact_ids) <= usable_ids for conclusion in supported
            ),
        }
        stages.append(
            StageRecord(
                stage_id="verification",
                title="Check the facts",
                explanation="This checks that every fact used is approved and that each passage it cites exists.",
                inputs={"passages_cited": len(source_ids)},
                outputs=verification,
                latency_ms=timer.ms(),
            )
        )
        return "\n".join(lines), citations, verification
