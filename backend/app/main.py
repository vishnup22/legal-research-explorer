from __future__ import annotations

import logging
import math
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Any

import grpc  # type: ignore[import-untyped]
import psycopg
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from neo4j.exceptions import DriverError, Neo4jError
from pydantic import AfterValidator, BaseModel, Field
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from app.auth import (
    COOKIE,
    LIFETIME_SECONDS,
    Reviewer,
    access_code_matches,
    client_address,
    create_session,
    end_session,
    require_reviewer,
    session_name,
    sign_in_limiter,
)
from app.corpus.mock import LIMITATIONS, MOCK_NOTICE
from app.embeddings.mock import MockEmbeddingProvider
from app.models import ApprovalState, SearchFilters
from app.services.benchmark import BenchmarkService
from app.services.facts import FactService, RecordFrozenError, now
from app.services.ingest import load_collection
from app.services.pipeline import PipelineService
from app.services.projection import project_embeddings
from app.services.search import SearchService
from app.settings import settings
from app.stores.neo4j_store import Neo4jStore
from app.stores.postgres import PostgresStore
from app.stores.qdrant_store import QdrantStore

logger = logging.getLogger("uvicorn.error")


class AppState:
    postgres: PostgresStore
    qdrant: QdrantStore
    neo4j: Neo4jStore
    embedder: MockEmbeddingProvider
    search: SearchService
    pipeline: PipelineService
    facts: FactService
    benchmark: BenchmarkService
    loaded: dict[str, int]


state = AppState()


def wait_until_ready(check: Callable[[], object]) -> None:
    for attempt in range(45):
        try:
            check()
            return
        except DATABASE_ERRORS:
            if attempt == 44:
                raise
            time.sleep(2)


DATABASE_ERRORS = (
    psycopg.OperationalError,
    DriverError,
    Neo4jError,
    ResponseHandlingException,
    UnexpectedResponse,
    grpc.RpcError,
)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    state.postgres, state.qdrant, state.neo4j = PostgresStore(), QdrantStore(), Neo4jStore()
    for check in (state.postgres.open, state.qdrant.ping, state.neo4j.ping):
        wait_until_ready(check)
    state.embedder = MockEmbeddingProvider()
    state.loaded = load_collection(state.postgres, state.qdrant, state.neo4j, state.embedder)
    state.search = SearchService(state.postgres, state.qdrant, state.neo4j, state.embedder)
    state.facts = FactService(state.postgres)
    state.pipeline = PipelineService(state.search, state.postgres, state.facts)
    state.benchmark = BenchmarkService(state.search)
    # The first query of each kind is slow while the databases plan it. Do that now, not in front
    # of a client.
    state.search.compare("late proposal", SearchFilters(), 5)
    yield
    state.postgres.close()
    state.neo4j.close()


app = FastAPI(title="Legal Research Explorer", version="1.0.0", lifespan=lifespan)


async def database_unavailable(_request: Request, exc: Exception) -> JSONResponse:
    name = (
        "PostgreSQL" if isinstance(exc, psycopg.Error)
        else "Neo4j" if isinstance(exc, DriverError | Neo4jError)
        else "Qdrant"
    )  # fmt: skip
    logger.error("%s request failed: %s", name, exc)
    return JSONResponse(
        status_code=503,
        content={"detail": f"The {name} database is not responding. Wait a minute and try again."},
    )


for error in DATABASE_ERRORS:
    app.add_exception_handler(error, database_unavailable)


def _problem(item: dict[str, Any]) -> str:
    # Text is cleaned before its length is checked, so Pydantic reports the length of a "value"
    # in "items". Say characters, as for any other text.
    context = item.get("ctx") or {}
    if isinstance(item.get("input"), str):
        if item["type"] == "too_long":
            return f"Use at most {context['max_length']} characters, not {context['actual_length']}"
        if item["type"] == "too_short":
            return f"Use at least {context['min_length']} characters, not {context['actual_length']}"
    return str(item["msg"]).removeprefix("Value error, ")


@app.exception_handler(RequestValidationError)
async def invalid_input(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """One readable sentence for each problem, instead of a list of error objects."""
    problems = []
    for item in exc.errors():
        where = str(item["loc"][-1]).replace("_", " ")
        problems.append(f"{where.capitalize()}: {_problem(item)}.")
    return JSONResponse(status_code=422, content={"detail": " ".join(problems)})


@app.exception_handler(RecordFrozenError)
async def record_frozen(_request: Request, _exc: RecordFrozenError) -> JSONResponse:
    return JSONResponse(
        status_code=409, content={"detail": "This record is frozen. Reopen it before changing facts."}
    )


def _readable(text: str) -> str:
    """Drop control characters, which PostgreSQL cannot store, and require real words."""
    cleaned = "".join(char if char.isprintable() else " " for char in text)
    cleaned = " ".join(cleaned.split())
    if sum(char.isalpha() for char in cleaned) < 2:
        raise ValueError("enter some words")
    return cleaned


Text = Annotated[str, AfterValidator(_readable)]


class SignInRequest(BaseModel):
    name: Annotated[Text, Field(max_length=80)]
    access_code: str = Field(default="", max_length=200)


class CompareRequest(BaseModel):
    query: Annotated[Text, Field(min_length=3, max_length=500)]
    top_k: int = Field(default=5, ge=1, le=10)
    agency: str | None = Field(default=None, max_length=120)
    outcome: str | None = Field(default=None, max_length=40)
    document_id: str | None = Field(default=None, max_length=80)
    issue: str | None = Field(default=None, max_length=80)


class PipelineRequest(BaseModel):
    question: Annotated[Text, Field(min_length=3, max_length=800)]


class RunReviewRequest(BaseModel):
    reviewed: bool


class FactReviewRequest(BaseModel):
    item_id: str = Field(min_length=2, max_length=80)
    approval: ApprovalState
    # Leave out to keep the current wording. Blank wording is refused, never ignored.
    statement: Annotated[Text, Field(max_length=2000)] | None = None


@app.get("/api/health")
def health(response: Response) -> dict[str, Any]:
    """Asks every database, so a stopped one is reported."""
    databases = {}
    for name, ping in (
        ("postgresql", state.postgres.ping),
        ("qdrant", state.qdrant.ping),
        ("neo4j", state.neo4j.ping),
    ):
        try:
            ping()
            databases[name] = "ok"
        except DATABASE_ERRORS:
            databases[name] = "not responding"
    healthy = all(status == "ok" for status in databases.values())
    response.status_code = 200 if healthy else 503
    return {"status": "ok" if healthy else "degraded", "databases": databases, "loaded": state.loaded}


@app.get("/api/session")
def session(request: Request) -> dict[str, Any]:
    return {
        "name": session_name(request.cookies.get(COOKIE)),
        "access_code_required": bool(settings.access_code),
        "client_name": settings.client_name,
        "notice": MOCK_NOTICE,
        "limitations": LIMITATIONS,
    }


@app.post("/api/session")
def sign_in(body: SignInRequest, request: Request, response: Response) -> dict[str, Any]:
    if settings.access_code:
        check = sign_in_limiter.check(client_address(request), access_code_matches(body.access_code))
        if check.retry_after:
            minutes = math.ceil(check.retry_after / 60)
            raise HTTPException(
                status_code=429,
                detail=f"Too many incorrect access codes. Try again in {minutes} minute{'s' * (minutes != 1)}.",
                headers={"Retry-After": str(math.ceil(check.retry_after))},
            )
        if not check.accepted:
            time.sleep(1)  # Slows down guessing.
            raise HTTPException(status_code=403, detail="That access code is not correct.")
    response.set_cookie(
        COOKIE,
        create_session(body.name),
        max_age=LIFETIME_SECONDS,
        httponly=True,
        samesite="strict",  # Other websites cannot use this session.
        secure=request.headers.get("x-forwarded-proto") == "https",
    )
    return {"name": body.name}


@app.delete("/api/session")
def sign_out(request: Request, response: Response) -> dict[str, Any]:
    end_session(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE)
    return {"name": None}


# Everything below needs a signed-in reviewer.
private = APIRouter(prefix="/api", dependencies=[Depends(require_reviewer)])


@private.get("/documents")
def documents() -> dict[str, Any]:
    return {"documents": state.postgres.list_documents()}


@private.get("/documents/{document_id}")
def document_detail(document_id: str) -> dict[str, Any]:
    bundle = state.postgres.get_document_bundle(document_id)
    if bundle is None:
        raise HTTPException(status_code=404, detail="Decision not found.")
    return {"bundle": bundle}


@private.get("/database/tables/{table_name}")
def table_preview(table_name: str) -> dict[str, Any]:
    try:
        preview = state.postgres.table_preview(table_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {**preview, "explanations": state.postgres.explain_representations()}


@private.get("/database/embeddings/{chunk_id}")
def embedding_detail(chunk_id: str) -> dict[str, Any]:
    postgres_row = state.postgres.embedding_for_chunk(chunk_id)
    qdrant_row = state.qdrant.point_for_chunk(chunk_id)
    if postgres_row is None or qdrant_row is None:
        raise HTTPException(status_code=404, detail="Passage not found.")
    return {
        "chunk_id": chunk_id,
        "postgres_pgvector": postgres_row,
        "qdrant": qdrant_row,
        "explanation": state.embedder.explain(),
    }


@private.get("/database/projection")
def projection() -> dict[str, Any]:
    return {
        "explanation": (
            "Each point is a passage. Points close together use similar wording. The picture "
            "flattens 48 numbers into 2, so distances are approximate."
        ),
        "points": [point.model_dump() for point in project_embeddings(state.postgres)],
    }


@private.get("/database/graph")
def graph(document_id: str | None = Query(default=None, max_length=80)) -> dict[str, Any]:
    view = state.neo4j.graph(document_id)
    return {
        "explanation": view.explanation,
        "qdrant_explanation": state.qdrant.explain(),
        "neo4j_explanation": state.neo4j.explain(),
        "graph": view.model_dump(),
    }


@private.post("/search/compare")
def compare(body: CompareRequest) -> dict[str, Any]:
    filters = SearchFilters(
        agency=body.agency or None,
        outcome=body.outcome or None,
        document_id=body.document_id or None,
        issue=body.issue or None,
    )
    return state.search.compare(body.query, filters, body.top_k).model_dump()


@private.post("/pipeline/run")
def pipeline_run(body: PipelineRequest) -> dict[str, Any]:
    return state.pipeline.run(body.question, top_k=5).model_dump()


@private.get("/pipeline")
def pipeline_list(
    limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0)
) -> dict[str, Any]:
    return {
        "runs": state.postgres.list_pipeline_runs(limit, offset),
        "total": state.postgres.count_pipeline_runs(),
    }


@private.get("/pipeline/{run_id}")
def pipeline_get(run_id: str) -> dict[str, Any]:
    payload = state.postgres.load_json("pipeline_runs", run_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="Saved answer not found.")
    return payload


@private.post("/pipeline/{run_id}/review")
def pipeline_review(run_id: str, body: RunReviewRequest, reviewer: Reviewer) -> dict[str, Any]:
    status = "reviewed_by_attorney" if body.reviewed else "awaiting_attorney_review"
    try:
        with state.postgres.edit_json("pipeline_runs", run_id) as edit:
            edit.payload["attorney_review_status"] = status
            edit.payload["reviewed_by"] = reviewer if body.reviewed else None
            edit.payload["reviewed_at"] = now() if body.reviewed else None
            for stage in edit.payload["stages"]:
                if stage["stage_id"] == "review":
                    stage["outputs"] = {"status": status}
            return edit.payload
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Saved answer not found.") from exc


@private.get("/facts")
def facts() -> dict[str, Any]:
    return {"record": state.facts.current().model_dump(), "history": state.facts.history()}


@private.post("/facts/review")
def facts_review(body: FactReviewRequest, reviewer: Reviewer) -> dict[str, Any]:
    try:
        record = state.facts.review_item(body.item_id, body.approval, body.statement, reviewer)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail="Fact not found.") from exc
    return {"record": record.model_dump()}


@private.post("/facts/freeze")
def facts_freeze(reviewer: Reviewer) -> dict[str, Any]:
    try:
        record = state.facts.freeze(reviewer)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"record": record.model_dump(), "history": state.facts.history()}


@private.post("/facts/reopen")
def facts_reopen(reviewer: Reviewer) -> dict[str, Any]:
    return {"record": state.facts.reopen(reviewer).model_dump(), "history": state.facts.history()}


@private.post("/facts/new-review")
def facts_new_review() -> dict[str, Any]:
    return {"record": state.facts.start_new_review().model_dump(), "history": state.facts.history()}


@private.get("/facts/history/{copy_id}")
def facts_saved_copy(copy_id: str) -> dict[str, Any]:
    payload = state.facts.saved_copy(copy_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="Saved review not found.")
    return {"record": payload}


@private.post("/benchmarks/run")
def benchmarks_run() -> dict[str, Any]:
    return state.benchmark.run().model_dump()


app.include_router(private)
