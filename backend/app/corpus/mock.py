"""The whole case collection. Every company, agency, rule, docket, and decision is invented."""

from __future__ import annotations

from app.models import (
    BenchmarkQuery,
    Chunk,
    Citation,
    FactItem,
    LegalDocument,
    Paragraph,
    Provenance,
)
from app.settings import settings

MOCK_NOTICE = (
    "MOCK DATA. Every case, company, agency, and rule in this application is invented for "
    "demonstration. Nothing here is legal authority, and nothing may be cited."
)

LIMITATIONS = [
    "All 8 decisions (40 passages) are invented, including the companies, agencies, and rules they name.",
    "No AI language model is used. Draft answers are assembled from stored passages or approved facts.",
    "Similarity search uses a simple word-based stand-in for an AI embedding model. It does not understand meaning.",
    "Accuracy scores come from 10 questions written for this collection. They do not predict results on real decisions.",
    "Fact checks compare times, numbers, names, negatives, and word order. They can miss a change in meaning and can flag a harmless rewording.",
    "Fact Review covers one decision, Harquinda Systems.",
    "Ask a Question chooses its workflow with whole-word rules, not by understanding the question. A question that names two or more decisions is not limited to either of them. A decision described only by its topic, such as \"the key personnel case\", is recognized only in questions about facts, parties, or relief. A word used in another sense can choose the wrong workflow: \"which\" together with \"search\" starts a search comparison.",
]


def _doc(
    *,
    doc_id: str,
    docket: str,
    protester: str,
    topic: str,
    decision_date: str,
    agency: str,
    awardee: str,
    outcome: str,
    issues: list[str],
    rules: list[str],
    paragraphs: list[str],
    citations: list[tuple[str, str]],
) -> LegalDocument:
    return LegalDocument(
        id=doc_id,
        citation=f"{docket}, {protester} (mock)",
        title=f"{protester} — {topic}",
        docket=docket,
        decision_date=decision_date,
        agency=agency,
        protester=protester,
        awardee=awardee,
        outcome=outcome,
        issues=issues,
        statutes=rules,
        full_text="\n\n".join(paragraphs),
        provenance=Provenance(
            source_system="Legal Research Explorer mock collection",
            source_label="mock-data",
            mock=True,
            collection_method="written_for_this_demonstration",
            embedding_model_id=settings.mock_embedding_model_id,
            notes=MOCK_NOTICE,
        ),
        metadata={
            "data": "mock",
            "forum": "Mock Protest Board",
            "matter_type": "bid protest",
            "source": "written for this demonstration",
        },
        paragraphs=[
            Paragraph(id=f"{doc_id}-p{index}", document_id=doc_id, para_index=index, text=text)
            for index, text in enumerate(paragraphs, start=1)
        ],
        chunks=[
            Chunk(
                id=f"{doc_id}-c{index}",
                document_id=doc_id,
                paragraph_id=f"{doc_id}-p{index}",
                chunk_index=index,
                text=text,
                token_count=len(text.split()),
            )
            for index, text in enumerate(paragraphs, start=1)
        ],
        citations=[
            Citation(from_document_id=doc_id, to_citation=target, context=context)
            for target, context in citations
        ],
    )


# In date order. A decision may cite only decisions dated before it.
MOCK_DOCUMENTS: list[LegalDocument] = [
    _doc(
        doc_id="mock-fendaro",
        docket="MOCK-101",
        protester="Fendaro Freight",
        topic="past performance relevancy",
        decision_date="2024-01-18",
        agency="Mock Shared Services Agency",
        awardee="Pellwick Logistics",
        outcome="denied",
        issues=["past performance", "relevancy", "evaluation record"],
        rules=["Mock Rule 5.1"],
        paragraphs=[
            "Fendaro Freight protested a Shared Services Agency freight-management award. Fendaro argued that the agency unreasonably found one of its referenced contracts only somewhat relevant.",
            "The solicitation defined relevancy by similarity of size, scope, and complexity to household-goods and freight forwarding for government offices. Fendaro's referenced contract involved overseas household goods, which the agency found only partly similar in scope.",
            "An agency has broad discretion in past performance evaluations. This Board will not substitute its judgment where the record shows a reasonable comparison to the solicitation's relevancy criteria.",
            "Fendaro disagrees with the weight the agency assigned to the referenced contract, but disagreement without a showing of unequal treatment or a departure from the solicitation is not enough.",
            "The protest is denied. The relevancy finding was consistent with the stated criteria and was documented in the evaluation worksheets.",
        ],
        citations=[
            ("Mock Rule 5.1", "Past performance must be evaluated against the solicitation criteria."),
        ],
    ),
    _doc(
        doc_id="mock-solmerra",
        docket="MOCK-102",
        protester="Solmerra Energy",
        topic="price realism",
        decision_date="2024-02-20",
        agency="Mock Energy Agency",
        awardee="Dravenholt Facilities",
        outcome="denied",
        issues=["price realism", "professional compensation", "performance risk"],
        rules=["Mock Rule 5.3"],
        paragraphs=[
            "Solmerra Energy protested an Energy Agency facilities-support award. Solmerra argued that Dravenholt's prices were unrealistically low and that the agency failed to perform a required price realism analysis.",
            "The solicitation stated that the agency would evaluate whether proposed professional employee compensation was realistic for the labor categories needed to perform the work. It did not require a price realism analysis of every other cost element.",
            "The evaluation record compares Dravenholt's compensation rates to incumbent rates and a market survey. Evaluators concluded that the rates did not pose a significant risk to performance.",
            "Where a solicitation provides for a realism review of professional compensation, the agency need not also conduct a broader price realism analysis unless the solicitation or circumstances require it.",
            "The protest is denied. The compensation realism review was reasonable and consistent with the solicitation.",
        ],
        citations=[
            ("Mock Rule 5.3", "Price and compensation analysis tools available to the agency."),
        ],
    ),
    _doc(
        doc_id="mock-cindralux",
        docket="MOCK-103",
        protester="Cindralux Cyber",
        topic="unsupported technical evaluation",
        decision_date="2024-03-12",
        agency="Mock Network Defense Agency",
        awardee="Ironvessa Defense",
        outcome="sustained",
        issues=["technical evaluation", "evaluation record", "cybersecurity"],
        rules=["Mock Rule 5.1", "Mock Rule 5.2"],
        paragraphs=[
            "Cindralux Cyber protested a Network Defense Agency cybersecurity operations award. Cindralux received a weakness for an allegedly incomplete incident-response playbook.",
            "The proposal included a playbook with roles, escalation paths, and after-action reporting. The evaluation narrative states only that the playbook was 'thin' and does not identify a solicitation requirement that Cindralux failed to meet.",
            "Agencies must evaluate proposals against the solicitation and document the basis for weaknesses. A conclusory statement that a proposal is thin, without pointing to missing required content, is not a reasonable evaluation.",
            "The agency later offered a post-protest explanation that the playbook lacked tabletop-exercise dates. That explanation does not appear in the contemporaneous record and cannot replace it.",
            "We sustain the protest. We recommend that the agency reevaluate the technical proposal and document any weakness by reference to the solicitation and the proposal text.",
        ],
        citations=[
            ("MOCK-101", "Cited for deference to documented evaluation judgments that apply stated criteria."),
            ("Mock Rule 5.1", "Evaluation must follow the solicitation criteria."),
        ],
    ),
    _doc(
        doc_id="mock-lorabeck",
        docket="MOCK-104",
        protester="Lorabeck Construction",
        topic="small business set-aside",
        decision_date="2024-04-16",
        agency="Mock Public Works Agency",
        awardee="Granovia Builders",
        outcome="denied",
        issues=["small business set-aside", "eligibility", "size status"],
        rules=["Mock Rule 7.1", "Mock Rule 7.2"],
        paragraphs=[
            "Lorabeck Construction protested a Public Works Agency construction set-aside. Lorabeck argued that Granovia Builders was not an eligible small business because of an alleged affiliation with a large regional contractor.",
            "Size-status protests are decided by the Mock Small Business Office, not by this Board, except in limited circumstances involving a contracting officer's failure to refer a timely size protest.",
            "The record shows that the contracting officer referred Lorabeck's size challenge to the Small Business Office within the required time. That office found Granovia to be small for the applicable industry category.",
            "This Board will not revisit the size determination. Lorabeck's remaining challenge to the agency's acceptance of that determination does not state a valid basis of protest.",
            "The protest is denied. The agency properly relied on the size determination in making award under the small business set-aside.",
        ],
        citations=[
            ("Mock Rule 7.1", "Notice of a total small business set-aside."),
            ("Mock Rule 7.2", "Size determinations bind the contracting officer."),
        ],
    ),
    _doc(
        doc_id="mock-brennivar",
        docket="MOCK-105",
        protester="Brennivar Medical",
        topic="unequal discussions",
        decision_date="2024-05-21",
        agency="Mock Health Agency",
        awardee="Quillisto Devices",
        outcome="sustained",
        issues=["unequal discussions", "technical evaluation", "prejudice"],
        rules=["Mock Rule 4.1"],
        paragraphs=[
            "Brennivar Medical protested a Health Agency award for patient-monitoring equipment. The solicitation permitted discussions but required that discussions be meaningful and even-handed.",
            "The agency conducted two rounds of discussions with Quillisto Devices and asked Quillisto to revise staffing assumptions that the evaluators considered a weakness. The agency did not raise a comparable staffing weakness with Brennivar, even though the evaluation worksheets used nearly identical language.",
            "Unequal discussions occur when an agency favors one offeror by identifying proposal defects to that firm while remaining silent with another firm whose proposal contained the same defect.",
            "The agency argued that the weaknesses were not identical. The contemporaneous record, however, uses the same evaluator phrases and does not explain the different treatment.",
            "We sustain the protest. We recommend that the agency reopen discussions, treat offerors equally, and make a new source-selection decision. Competitive prejudice is established because Brennivar had a substantial chance of receiving award after equal discussions.",
        ],
        citations=[
            ("MOCK-103", "Cited for the rule that technical judgments must be documented in the contemporaneous record."),
            ("Mock Rule 4.1", "Discussions must be meaningful and not favor one offeror."),
        ],
    ),
    _doc(
        doc_id="mock-harquinda",
        docket="MOCK-106",
        protester="Harquinda Systems",
        topic="late proposal submission",
        decision_date="2024-06-25",
        agency="Mock Maritime Agency",
        awardee="Tarquell Logistics",
        outcome="sustained",
        issues=["late submission", "prejudice", "solicitation deadline"],
        rules=["Mock Rule 3.1", "Mock Rule 3.2"],
        paragraphs=[
            "Harquinda Systems protested the Maritime Agency's rejection of its proposal for logistics software support and requested that the agency accept the proposal for evaluation and reconsider the award. The solicitation stated that proposals were due at 2:00 p.m. Eastern Time on 14 March 2024, and that the agency email server clock would control timeliness.",
            "Harquinda transmitted its proposal at 1:58 p.m. according to the protester's mail client. The agency server recorded receipt at 2:04 p.m. The contracting officer rejected the proposal as late and made award to Tarquell Logistics.",
            "The record does not show that the agency server clock was synchronized or that offerors were warned of a known delay in the agency mailbox. Harquinda's proposal was otherwise complete and would have been eligible for evaluation.",
            "A late proposal may be considered only in the narrow circumstances described in the solicitation and Mock Rule 3.1. Where the agency's own receiving system created the apparent lateness, rejection can deny the protester a fair chance of award.",
            "We sustain the protest. We recommend that the agency accept the proposal for evaluation if it confirms that the proposal left the protester's control before the deadline and that agency receipt delay caused the recorded lateness. We also recommend that the agency reimburse the protester's reasonable protest costs.",
        ],
        citations=[
            ("MOCK-105", "Cited for the requirement that the record support a finding of competitive prejudice."),
            ("Mock Rule 3.1", "Late proposal rule applied to the recorded receipt time."),
        ],
    ),
    _doc(
        doc_id="mock-marrowyn",
        docket="MOCK-107",
        protester="Marrowyn Analytics",
        topic="organizational conflict of interest",
        decision_date="2024-08-06",
        agency="Mock Public Safety Agency",
        awardee="Kestovar Insight",
        outcome="sustained",
        issues=["organizational conflict of interest", "evaluation", "mitigation"],
        rules=["Mock Rule 6.1"],
        paragraphs=[
            "Marrowyn Analytics protested a Public Safety Agency analytics award. Kestovar Insight, the awardee, had drafted portions of the performance work statement under an earlier support contract.",
            "Mock Rule 6.1 requires the contracting officer to identify and evaluate potential organizational conflicts of interest and to avoid, neutralize, or mitigate them before award.",
            "The contracting officer's file contains a one-sentence statement that no conflict existed. It does not analyze Kestovar's unequal access to non-public information or its role in shaping requirements that later favored Kestovar's proprietary approach.",
            "A conflict analysis that does not address unequal access to information is unreasonable. The protester need not prove that Kestovar actually used the information; the failure to investigate is itself a procurement defect.",
            "We sustain the protest. We recommend that the agency perform and document a conflict-of-interest analysis and, if a conflict is confirmed, implement a mitigation plan before making a new award decision.",
        ],
        citations=[
            ("MOCK-105", "Cited for the need to document even-handed procurement judgments."),
            ("Mock Rule 6.1", "Contracting officer duties to identify and mitigate conflicts."),
        ],
    ),
    _doc(
        doc_id="mock-pinovar",
        docket="MOCK-108",
        protester="Pinovar Laboratory",
        topic="key personnel substitution",
        decision_date="2024-09-17",
        agency="Mock Science Agency",
        awardee="Quorrell Research",
        outcome="sustained",
        issues=["key personnel", "material misrepresentation", "evaluation"],
        rules=["Mock Rule 5.1", "Mock Rule 8.1"],
        paragraphs=[
            "Pinovar Laboratory protested a Science Agency research-support award. Quorrell Research proposed a named program director. After award, Quorrell announced that the director would not join the project.",
            "An offeror may not knowingly propose key personnel that it does not reasonably expect to furnish. A material misrepresentation that the agency relied upon in evaluation can require corrective action.",
            "The record contains an email, dated before proposal submission, in which the proposed director declined the role. Quorrell's proposal nevertheless included the director's resume and a signed letter of commitment.",
            "The evaluators assigned a strength specifically to the director's experience. The substitution therefore affected the evaluation and the source-selection decision.",
            "We sustain the protest. We recommend that the agency investigate the misrepresentation, reevaluate proposals without the unavailable key person, and make a new award decision.",
        ],
        citations=[
            ("MOCK-103", "Cited for reliance on the contemporaneous evaluation record."),
            ("Mock Rule 8.1", "Offerors must reasonably expect to furnish the key personnel they propose."),
        ],
    ),
]


GOLD_QUERIES: list[BenchmarkQuery] = [
    BenchmarkQuery(
        id="q-late",
        query="When may a late proposal still be considered if the agency clock caused the delay?",
        relevant_chunk_ids=["mock-harquinda-c2", "mock-harquinda-c3", "mock-harquinda-c4"],
        graded={"mock-harquinda-c4": 3, "mock-harquinda-c3": 2, "mock-harquinda-c2": 2, "mock-harquinda-c1": 1},
    ),
    BenchmarkQuery(
        id="q-discussions",
        query="unequal discussions with offerors during proposal revisions",
        relevant_chunk_ids=["mock-brennivar-c2", "mock-brennivar-c3", "mock-brennivar-c5"],
        graded={"mock-brennivar-c3": 3, "mock-brennivar-c2": 3, "mock-brennivar-c5": 2, "mock-brennivar-c4": 1},
    ),
    BenchmarkQuery(
        id="q-conflict",
        query="organizational conflict of interest unequal access to information",
        relevant_chunk_ids=["mock-marrowyn-c2", "mock-marrowyn-c3", "mock-marrowyn-c4"],
        graded={"mock-marrowyn-c4": 3, "mock-marrowyn-c3": 3, "mock-marrowyn-c2": 2, "mock-marrowyn-c1": 1},
    ),
    BenchmarkQuery(
        id="q-realism",
        query="price realism analysis of professional employee compensation",
        relevant_chunk_ids=["mock-solmerra-c2", "mock-solmerra-c3", "mock-solmerra-c4"],
        graded={"mock-solmerra-c3": 3, "mock-solmerra-c2": 2, "mock-solmerra-c4": 2, "mock-solmerra-c1": 1},
    ),
    BenchmarkQuery(
        id="q-personnel",
        query="key personnel substitution and material misrepresentation",
        relevant_chunk_ids=["mock-pinovar-c2", "mock-pinovar-c3", "mock-pinovar-c4"],
        graded={"mock-pinovar-c2": 3, "mock-pinovar-c3": 3, "mock-pinovar-c4": 2, "mock-pinovar-c5": 1},
    ),
    # Cite-check questions, one for each citation between decisions. Each is answered by a
    # holding plus the passage, in the cited decision, that states the point it is cited for.
    BenchmarkQuery(
        id="q-cited-late",
        kind="cited_authority",
        query="late proposal caused by agency delay: the holding and the decision it cites",
        relevant_chunk_ids=["mock-harquinda-c4", "mock-brennivar-c5"],
        graded={"mock-harquinda-c4": 3, "mock-brennivar-c5": 3},
    ),
    BenchmarkQuery(
        id="q-cited-discussions",
        kind="cited_authority",
        query="unequal discussions: the holding and the decision it cites",
        relevant_chunk_ids=["mock-brennivar-c3", "mock-cindralux-c3", "mock-cindralux-c4"],
        graded={"mock-brennivar-c3": 3, "mock-cindralux-c3": 3, "mock-cindralux-c4": 2},
    ),
    BenchmarkQuery(
        id="q-cited-conflict",
        kind="cited_authority",
        query="organizational conflict of interest: the holding and the decision it cites",
        relevant_chunk_ids=["mock-marrowyn-c4", "mock-brennivar-c4"],
        graded={"mock-marrowyn-c4": 3, "mock-brennivar-c4": 3},
    ),
    BenchmarkQuery(
        id="q-cited-evaluation",
        kind="cited_authority",
        query="unsupported technical weakness: the holding and the decision it cites",
        relevant_chunk_ids=["mock-cindralux-c3", "mock-fendaro-c3", "mock-fendaro-c5"],
        graded={"mock-cindralux-c3": 3, "mock-fendaro-c3": 3, "mock-fendaro-c5": 2},
    ),
    BenchmarkQuery(
        id="q-cited-personnel",
        kind="cited_authority",
        query="key personnel misrepresentation: the holding and the decision it cites",
        relevant_chunk_ids=["mock-pinovar-c2", "mock-cindralux-c3", "mock-cindralux-c4"],
        graded={"mock-pinovar-c2": 3, "mock-cindralux-c4": 3, "mock-cindralux-c3": 2},
    ),
]


def get_document(document_id: str) -> LegalDocument | None:
    return next((document for document in MOCK_DOCUMENTS if document.id == document_id), None)


FACT_DOCUMENT_ID = "mock-harquinda"

FACT_ITEMS: list[FactItem] = [
    FactItem(
        id="F-party-protester",
        label="Protester",
        category="party",
        statement="Harquinda Systems is the protester.",
        status="established",
        source_chunk_ids=["mock-harquinda-c1"],
    ),
    FactItem(
        id="F-party-agency",
        label="Agency",
        category="party",
        statement="The Maritime Agency is the contracting agency.",
        status="established",
        source_chunk_ids=["mock-harquinda-c1"],
    ),
    FactItem(
        id="F-party-awardee",
        label="Awardee",
        category="party",
        statement="Tarquell Logistics received the award.",
        status="established",
        source_chunk_ids=["mock-harquinda-c2"],
    ),
    FactItem(
        id="F-relief",
        label="Relief requested",
        category="requested_relief",
        statement="Harquinda requests that the Maritime Agency accept its proposal for evaluation and reconsider the award.",
        status="asserted",
        source_chunk_ids=["mock-harquinda-c1"],
    ),
    FactItem(
        id="F-deadline",
        label="Submission deadline",
        category="established_fact",
        statement="The solicitation deadline was 2:00 p.m. Eastern Time on 14 March 2024, and the agency email server clock would control timeliness.",
        status="established",
        source_chunk_ids=["mock-harquinda-c1"],
    ),
    FactItem(
        id="F-protester-clock",
        label="Time sent",
        category="asserted_fact",
        statement="Harquinda asserts that it transmitted the proposal at 1:58 p.m. according to its mail client.",
        status="asserted",
        source_chunk_ids=["mock-harquinda-c2"],
    ),
    FactItem(
        id="F-agency-clock",
        label="Time received",
        category="established_fact",
        statement="The agency server recorded receipt at 2:04 p.m.",
        status="established",
        source_chunk_ids=["mock-harquinda-c2"],
    ),
    FactItem(
        id="F-clock-sync",
        label="Cause of the delay",
        category="disputed_fact",
        statement="Whether the agency server clock was synchronized, and whether agency mailbox delay caused the recorded lateness, is disputed.",
        status="disputed",
        source_chunk_ids=["mock-harquinda-c3"],
    ),
    FactItem(
        id="F-complete",
        label="Proposal completeness",
        category="established_fact",
        statement="Harquinda's proposal was otherwise complete and would have been eligible for evaluation.",
        status="established",
        source_chunk_ids=["mock-harquinda-c3"],
    ),
    FactItem(
        id="F-evidence",
        label="Evidence in the record",
        category="supporting_evidence",
        statement="The record includes the solicitation deadline language and the agency receipt timestamp.",
        status="established",
        source_chunk_ids=["mock-harquinda-c1", "mock-harquinda-c2"],
    ),
    FactItem(
        id="F-claim",
        label="Protester's claim",
        category="legal_claim",
        statement="Harquinda claims the Maritime Agency unreasonably rejected a proposal that was late only because of the agency receiving system.",
        status="allegation",
        source_chunk_ids=["mock-harquinda-c4"],
    ),
    FactItem(
        id="F-argument",
        label="Protester's argument",
        category="argument",
        statement="If agency receipt delay caused the recorded lateness, rejection denied Harquinda a fair chance of award.",
        status="inference",
        source_chunk_ids=["mock-harquinda-c4"],
    ),
    FactItem(
        id="F-counter",
        label="Agency's position",
        category="counterargument",
        statement="The Maritime Agency's position is that the solicitation made the agency server clock controlling, so a 2:04 p.m. receipt is late.",
        status="asserted",
        source_chunk_ids=["mock-harquinda-c1", "mock-harquinda-c2"],
    ),
]
