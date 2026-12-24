"""Permission-filtered hybrid retrieval: pgvector semantic search + Postgres full-text search,
fused with Reciprocal Rank Fusion.

The permission condition is part of both SQL queries, so chunks the user may not read are never
loaded into memory, let alone sent to the LLM. Only the current version of ready documents is
searched, and only vectors made by the current embedding model.
"""
import uuid
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import func, literal_column, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.chunk import DocumentChunk
from backend.models.document import Document, DocumentStatus
from backend.models.user import User
from backend.services.authorization import readable_documents_condition
from backend.services.embeddings import embed_query, model_tag
from backend.services.gemini import AIClient, AIError

RRF_K = 60
CANDIDATES = 30


@dataclass
class Hit:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    file_type: str
    version: int
    document_updated_at: datetime
    chunk_index: int
    page_number: int | None
    content: str
    score: float = 0.0
    semantic_rank: int | None = None
    keyword_rank: int | None = None
    rerank_score: float | None = None
    extra: dict = field(default_factory=dict)


def _base(user: User):
    return (
        select(
            DocumentChunk.id,
            DocumentChunk.document_id,
            Document.title,
            Document.file_type,
            DocumentChunk.version,
            Document.updated_at,
            DocumentChunk.chunk_index,
            DocumentChunk.page_number,
            DocumentChunk.content,
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentChunk.organization_id == user.organization_id,
            readable_documents_condition(user),
            Document.status == DocumentStatus.READY.value,
            DocumentChunk.version == Document.current_version,
        )
    )


def _hit(row) -> Hit:
    return Hit(
        chunk_id=row[0], document_id=row[1], document_title=row[2], file_type=row[3], version=row[4],
        document_updated_at=row[5], chunk_index=row[6], page_number=row[7], content=row[8],
    )


async def keyword_search(db: AsyncSession, user: User, query: str, limit: int = CANDIDATES) -> list[Hit]:
    tsquery = func.websearch_to_tsquery("english", query)
    rank = func.ts_rank_cd(DocumentChunk.content_tsv, tsquery)
    stmt = _base(user).where(DocumentChunk.content_tsv.op("@@")(tsquery)).order_by(rank.desc()).limit(limit)
    return [_hit(r) for r in (await db.execute(stmt)).all()]


_iterative_scan: bool | None = None


async def _supports_iterative_scan(db: AsyncSession) -> bool:
    """hnsw.iterative_scan exists from pgvector 0.8.0; older versions reject the setting."""
    global _iterative_scan
    if _iterative_scan is None:
        version = (await db.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'"))).scalar()
        try:
            _iterative_scan = tuple(int(p) for p in (version or "0").split(".")[:2]) >= (0, 8)
        except ValueError:
            _iterative_scan = False
    return _iterative_scan


async def semantic_search(db: AsyncSession, user: User, vector: list[float], limit: int = CANDIDATES) -> list[Hit]:
    # Larger candidate list so filtering after the HNSW scan still leaves enough rows.
    await db.execute(text("SET LOCAL hnsw.ef_search = 100"))
    if await _supports_iterative_scan(db):
        await db.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
    distance = DocumentChunk.embedding.cosine_distance(vector)
    stmt = (
        _base(user)
        .add_columns(distance.label("distance"))
        .where(DocumentChunk.embedding.is_not(None), DocumentChunk.embedding_model == model_tag())
        .order_by(literal_column("distance"))
        .limit(limit)
    )
    hits = []
    for r in (await db.execute(stmt)).all():
        h = _hit(r)
        h.extra["similarity"] = round(1 - float(r[9]), 4)
        hits.append(h)
    return hits


def reciprocal_rank_fusion(*ranked_lists: list[Hit], k: int = RRF_K) -> list[Hit]:
    fused: dict[uuid.UUID, Hit] = {}
    for list_no, hits in enumerate(ranked_lists):
        for rank, hit in enumerate(hits, start=1):
            current = fused.setdefault(hit.chunk_id, hit)
            current.score += 1.0 / (k + rank)
            if list_no == 0:
                current.semantic_rank = rank
            else:
                current.keyword_rank = rank
            if "similarity" in hit.extra:
                current.extra["similarity"] = hit.extra["similarity"]
    return sorted(fused.values(), key=lambda h: h.score, reverse=True)


async def hybrid_search(
    db: AsyncSession, user: User, query: str, ai: AIClient | None, limit: int = 20
) -> tuple[list[Hit], dict]:
    info = {"semantic": 0, "keyword": 0, "semantic_error": None}
    semantic: list[Hit] = []
    if ai is not None:
        try:
            vector = await embed_query(ai, query)
            semantic = await semantic_search(db, user, vector)
        except AIError as exc:
            info["semantic_error"] = str(exc)[:200]  # degrade to keyword-only rather than fail
    keyword = await keyword_search(db, user, query)
    info["semantic"], info["keyword"] = len(semantic), len(keyword)
    return reciprocal_rank_fusion(semantic, keyword)[:limit], info
