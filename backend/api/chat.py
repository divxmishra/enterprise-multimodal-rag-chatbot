"""Conversations, grounded answers with citations, and permission-filtered search.

Conversations belong to one user in one organization; anyone else gets 404. Citations are
re-checked against the reader's current permissions every time a conversation is loaded, so a
revoked or deleted document is never shown again.
"""
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import settings
from backend.database import get_db
from backend.dependencies import require_permission
from backend.models.chat import Conversation, Message
from backend.models.document import Document
from backend.models.user import User
from backend.schemas.chat import (
    ConversationCreate,
    ConversationDetail,
    ConversationResponse,
    ConversationUpdate,
    ExchangeResponse,
    MessageCreate,
    MessageResponse,
    SearchHit,
    SearchResponse,
)
from backend.services import guardrails
from backend.services.audit_service import record_event
from backend.services.authorization import Perm, readable_documents_condition
from backend.services.gemini import AIError, get_ai, interactive
from backend.services.hybrid_search import hybrid_search
from backend.services.rag_pipeline import RagAnswer, answer_question
from backend.services.sensitive_detector import mask
from backend.utils.rate_limit import client_ip, limiter

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["Chat"])
search_router = APIRouter(prefix="/api/search", tags=["Search"])

CHAT = Depends(require_permission(Perm.CHAT_USE))
BLOCKED = (
    "I can't help with that request. I only answer questions using documents you are allowed to read, "
    "and I can't change or reveal my instructions."
)
DEMO_DAILY_CHAT_LIMIT = 200


def _rate_limit(request: Request, user: User) -> None:
    limiter.hit(f"chat:{user.id}", settings.CHAT_RATE_LIMIT_PER_MINUTE, 60)
    if user.is_demo:
        # The demo account is shared by everyone, so also limit per visitor and per day.
        limiter.hit(f"chat-demo-ip:{client_ip(request)}", 5, 60)
        limiter.hit("chat-demo-day", DEMO_DAILY_CHAT_LIMIT, 86400)


async def _own_conversation(db: AsyncSession, user: User, conversation_id: uuid.UUID) -> Conversation:
    conv = (
        await db.execute(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.user_id == user.id,
                Conversation.organization_id == user.organization_id,
            )
        )
    ).scalar_one_or_none()
    if conv is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conv


async def _messages(db: AsyncSession, conv_id: uuid.UUID) -> list[Message]:
    return list(
        (await db.execute(select(Message).where(Message.conversation_id == conv_id).order_by(Message.created_at))).scalars()
    )


async def _visible_citations(db: AsyncSession, user: User, messages: list[Message]) -> dict[str, bool]:
    ids = {c.get("document_id") for m in messages for c in (m.citations or [])}
    ids = {uuid.UUID(i) for i in ids if i}
    if not ids:
        return {}
    readable = set(
        (await db.execute(select(Document.id).where(Document.id.in_(ids), readable_documents_condition(user)))).scalars()
    )
    return {str(i): i in readable for i in ids}


def _message_out(m: Message, visible: dict[str, bool] | None = None) -> MessageResponse:
    citations = []
    for c in m.citations or []:
        if visible is not None and not visible.get(c.get("document_id"), False):
            citations.append({"source_id": c.get("source_id"), "unavailable": True,
                              "document_title": "Document no longer available to you"})
        else:
            citations.append(c)
    return MessageResponse(id=m.id, role=m.role, content=m.content, status=m.status, citations=citations,
                           created_at=m.created_at)


def _history(messages: list[Message]) -> list[tuple[str, str]]:
    return [(m.role, m.content) for m in messages if m.status == "ok"]


async def _run_rag(db: AsyncSession, request: Request, user: User, question: str, history) -> RagAnswer:
    if guardrails.looks_like_injection(question):
        record_event(db, "chat.blocked", request=request, actor_user_id=user.id, organization_id=user.organization_id,
                     details={"reason": "prompt_injection", "length": len(question)})
        return RagAnswer("blocked", BLOCKED)
    ai = get_ai()
    interactive.set(True)
    if ai is None:
        return RagAnswer("failed", "The AI service is not configured yet. An administrator needs to set the Gemini API key.",
                         meta={"error": "not_configured"})
    try:
        return await answer_question(db, user, question, history, ai)
    except AIError as exc:
        logger.warning("Answer generation failed: %s", exc)
        busy = exc.retryable
        text = ("The AI service is busy right now (free-tier limits). Please retry in a minute."
                if busy else "The answer could not be generated. Please retry.")
        return RagAnswer("failed", text, meta={"error": str(exc)[:200]})


# ---------- conversations ----------

@router.post("/conversations", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_conversation(body: ConversationCreate, current_user: User = CHAT, db: AsyncSession = Depends(get_db)):
    conv = Conversation(organization_id=current_user.organization_id, user_id=current_user.id,
                        title=(body.title or "").strip() or "New conversation")
    db.add(conv)
    await db.commit()
    await db.refresh(conv)
    return conv


@router.get("/conversations", response_model=list[ConversationResponse])
async def list_conversations(
    limit: int = Query(50, ge=1, le=200), current_user: User = CHAT, db: AsyncSession = Depends(get_db)
):
    rows = (
        await db.execute(
            select(Conversation)
            .where(Conversation.user_id == current_user.id, Conversation.organization_id == current_user.organization_id)
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
        )
    ).scalars()
    return list(rows)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(conversation_id: uuid.UUID, current_user: User = CHAT, db: AsyncSession = Depends(get_db)):
    conv = await _own_conversation(db, current_user, conversation_id)
    messages = await _messages(db, conv.id)
    visible = await _visible_citations(db, current_user, messages)
    return ConversationDetail(
        id=conv.id, title=conv.title, created_at=conv.created_at, updated_at=conv.updated_at,
        messages=[_message_out(m, visible) for m in messages],
    )


@router.patch("/conversations/{conversation_id}", response_model=ConversationResponse)
async def rename_conversation(
    conversation_id: uuid.UUID, body: ConversationUpdate, current_user: User = CHAT, db: AsyncSession = Depends(get_db)
):
    conv = await _own_conversation(db, current_user, conversation_id)
    conv.title = body.title.strip()
    await db.commit()
    await db.refresh(conv)
    return conv


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(conversation_id: uuid.UUID, current_user: User = CHAT, db: AsyncSession = Depends(get_db)):
    conv = await _own_conversation(db, current_user, conversation_id)
    await db.delete(conv)
    await db.commit()


@router.post("/conversations/{conversation_id}/messages", response_model=ExchangeResponse)
async def send_message(
    conversation_id: uuid.UUID, body: MessageCreate, request: Request,
    current_user: User = CHAT, db: AsyncSession = Depends(get_db),
):
    conv = await _own_conversation(db, current_user, conversation_id)
    try:
        question = guardrails.clean_question(body.content)
    except guardrails.GuardrailViolation as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    _rate_limit(request, current_user)
    history = _history(await _messages(db, conv.id))

    user_msg = Message(conversation_id=conv.id, role="user", content=question, status="ok")
    db.add(user_msg)
    if conv.title == "New conversation":
        conv.title = question[:80] + ("…" if len(question) > 80 else "")
    await db.flush()

    result = await _run_rag(db, request, current_user, question, history)
    assistant = Message(conversation_id=conv.id, role="assistant", content=result.content, status=result.status,
                        citations=result.citations, meta=result.meta)
    db.add(assistant)
    conv.updated_at = func.now()
    await db.commit()
    await db.refresh(conv)
    await db.refresh(user_msg)
    await db.refresh(assistant)
    return ExchangeResponse(conversation=ConversationResponse.model_validate(conv),
                            user_message=_message_out(user_msg), assistant_message=_message_out(assistant))


@router.post("/conversations/{conversation_id}/messages/{message_id}/retry", response_model=MessageResponse)
async def retry_message(
    conversation_id: uuid.UUID, message_id: uuid.UUID, request: Request,
    current_user: User = CHAT, db: AsyncSession = Depends(get_db),
):
    conv = await _own_conversation(db, current_user, conversation_id)
    messages = await _messages(db, conv.id)
    index = next((i for i, m in enumerate(messages) if m.id == message_id), None)
    if index is None or messages[index].role != "assistant":
        raise HTTPException(status_code=404, detail="Message not found")
    target = messages[index]
    if target.status != "failed":
        raise HTTPException(status_code=409, detail="Only failed answers can be retried")
    question = next((m for m in reversed(messages[:index]) if m.role == "user"), None)
    if question is None:
        raise HTTPException(status_code=409, detail="No question to retry")
    _rate_limit(request, current_user)
    history = _history(messages[: messages.index(question)])
    result = await _run_rag(db, request, current_user, question.content, history)
    target.content, target.status, target.citations, target.meta = result.content, result.status, result.citations, result.meta
    await db.commit()
    await db.refresh(target)
    return _message_out(target)


# ---------- search ----------

@search_router.get("", response_model=SearchResponse)
async def search(
    request: Request,
    q: str = Query(..., min_length=1, max_length=500),
    limit: int = Query(10, ge=1, le=30),
    current_user: User = Depends(require_permission(Perm.DOCUMENTS_READ)),
    db: AsyncSession = Depends(get_db),
):
    limiter.hit(f"search:{current_user.id}", settings.CHAT_RATE_LIMIT_PER_MINUTE * 2, 60)
    if current_user.is_demo:
        limiter.hit(f"search-demo-ip:{client_ip(request)}", 10, 60)
    try:
        query = guardrails.clean_question(q)
    except guardrails.GuardrailViolation as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    interactive.set(True)
    hits, info = await hybrid_search(db, current_user, query, get_ai(), limit=limit)
    return SearchResponse(
        query=query,
        semantic=info["semantic"] > 0,
        hits=[
            SearchHit(document_id=h.document_id, document_title=h.document_title, file_type=h.file_type,
                      page_number=h.page_number, chunk_index=h.chunk_index, snippet=mask(h.content[:300]),
                      score=round(h.score, 5))
            for h in hits
        ],
    )
