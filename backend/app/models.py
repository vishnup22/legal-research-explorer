from typing import Any, Literal

from pydantic import BaseModel, Field

FactStatus = Literal["asserted", "disputed", "established", "allegation", "inference"]
ApprovalState = Literal["pending", "approved", "rejected", "revised"]
WorkflowName = Literal["grounded_answer", "search_comparison", "fact_constrained_review"]
SearchMethod = Literal[
    "postgres_fts",
    "postgres_pgvector",
    "qdrant_dense",
    "hybrid",
    "hybrid_graph",
]


class Provenance(BaseModel):
    source_system: str
    source_label: str
    mock: bool
    collection_method: str
    embedding_model_id: str
    notes: str


class Citation(BaseModel):
    from_document_id: str
    to_citation: str
    context: str


class Paragraph(BaseModel):
    id: str
    document_id: str
    para_index: int
    text: str


class Chunk(BaseModel):
    id: str
    document_id: str
    paragraph_id: str
    chunk_index: int
    text: str
    token_count: int


class LegalDocument(BaseModel):
    id: str
    citation: str
    title: str
    docket: str
    decision_date: str
    agency: str
    protester: str
    awardee: str
    outcome: str
    issues: list[str]
    statutes: list[str]
    full_text: str
    provenance: Provenance
    metadata: dict[str, str]
    paragraphs: list[Paragraph]
    chunks: list[Chunk]
    citations: list[Citation]


# A passage whose similarity to the question is not above this shares nothing with it. Such
# passages all tie at zero, and each database breaks the tie its own way, so they are not results.
MIN_SIMILARITY = 1e-6


class SearchFilters(BaseModel):
    agency: str | None = None
    outcome: str | None = None
    document_id: str | None = None
    issue: str | None = None


class SearchHit(BaseModel):
    rank: int
    chunk_id: str
    document_id: str
    citation: str
    title: str
    passage: str
    score: float
    method: SearchMethod
    unique_to_method: bool = False
    graph_reason: str | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


class MethodResult(BaseModel):
    method: SearchMethod
    label: str
    explanation: str
    latency_ms: float
    hits: list[SearchHit]
    unique_chunk_ids: list[str]


class ComparisonResponse(BaseModel):
    query: str
    filters: SearchFilters
    embedding_model_id: str
    top_k: int
    # False when the question shares too little with the collection to search for it.
    on_topic: bool
    methods: list[MethodResult]
    overlap_notes: list[str]


class GraphNode(BaseModel):
    id: str
    label: str
    kind: str
    properties: dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    relation: str
    detail: str | None = None


class GraphView(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]
    explanation: str


class VectorPoint(BaseModel):
    chunk_id: str
    document_id: str
    citation: str
    x: float
    y: float
    preview: str


class StageRecord(BaseModel):
    stage_id: str
    title: str
    explanation: str
    inputs: dict[str, Any]
    outputs: dict[str, Any]
    latency_ms: float


class PipelineRun(BaseModel):
    run_id: str
    question: str
    workflow: WorkflowName
    stages: list[StageRecord]
    answer: str
    citations: list[str]
    verification: dict[str, Any]
    attorney_review_status: str
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    distinguishes: dict[str, str]


class FactItem(BaseModel):
    id: str
    label: str
    category: Literal[
        "party",
        "requested_relief",
        "asserted_fact",
        "disputed_fact",
        "established_fact",
        "supporting_evidence",
        "legal_claim",
        "argument",
        "counterargument",
    ]
    statement: str
    status: FactStatus
    source_chunk_ids: list[str]
    approval: ApprovalState = "pending"
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    validation_issues: list[str] = Field(default_factory=list)


class Conclusion(BaseModel):
    id: str
    statement: str
    depends_on_fact_ids: list[str]
    depends_on_authority_ids: list[str]
    kind: Literal["legal_analysis", "inference"]
    supported: bool
    invalidation_reason: str | None = None


class FactRecord(BaseModel):
    case_id: str
    document_id: str
    citation: str
    items: list[FactItem]
    conclusions: list[Conclusion]
    frozen: bool = False
    frozen_by: str | None = None
    frozen_at: str | None = None
    # Who last reopened a frozen record, and when. Freezing again keeps it, so the next frozen
    # copy shows that the record was reopened. Records saved before this field read as None.
    reopened_by: str | None = None
    reopened_at: str | None = None


class BenchmarkQuery(BaseModel):
    id: str
    query: str
    relevant_chunk_ids: list[str]
    graded: dict[str, int]
    kind: Literal["direct", "cited_authority"] = "direct"


class MetricValue(BaseModel):
    name: str
    value: float
    unit: str = ""


class MethodBenchmark(BaseModel):
    method: SearchMethod
    metrics: list[MetricValue]
    per_query: list[dict[str, Any]]


class BenchmarkReport(BaseModel):
    run_id: str
    embedding_model_id: str
    corpus_size_chunks: int
    queries: list[BenchmarkQuery]
    methods: list[MethodBenchmark]
    notes: list[str]
