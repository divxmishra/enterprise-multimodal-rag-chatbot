"""Embedding generation through Gemini (gemini-embedding-001, 768 dimensions, normalised).

High-risk values (card numbers, government ids, secrets) are masked before text leaves the system.
`model_tag` is stored on each chunk so incompatible models are never mixed in one search.
"""
from backend.config import settings
from backend.services.gemini import AIClient
from backend.services.sensitive_detector import mask


def model_tag() -> str:
    return f"{settings.GEMINI_EMBEDDING_MODEL}@{settings.EMBEDDING_DIMENSIONS}"


async def embed_documents(ai: AIClient, texts: list[str]) -> list[list[float]]:
    return await ai.embed([mask(t) for t in texts], "RETRIEVAL_DOCUMENT")


async def embed_query(ai: AIClient, text: str) -> list[float]:
    return (await ai.embed([mask(text)], "RETRIEVAL_QUERY"))[0]
