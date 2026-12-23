"""Split extracted text into overlapping chunks that never cross a page boundary.

Chunks stay on one page so every citation can name its page. Splitting prefers paragraph, then
line, then sentence boundaries, and only cuts inside a sentence when it has to.
"""
import re
from dataclasses import dataclass

_SENTENCE_END = re.compile(r"(?<=[.!?।])\s+")


@dataclass
class Chunk:
    index: int
    page_number: int | None
    content: str


def _pieces(text: str, size: int) -> list[str]:
    """Break text into pieces no longer than `size`, at the most natural boundary available."""
    out: list[str] = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if len(para) <= size:
            out.append(para)
            continue
        for line in para.split("\n"):
            line = line.strip()
            if not line:
                continue
            if len(line) <= size:
                out.append(line)
                continue
            for sentence in _SENTENCE_END.split(line):
                while len(sentence) > size:
                    cut = sentence.rfind(" ", 0, size)
                    cut = cut if cut > size // 2 else size
                    out.append(sentence[:cut].strip())
                    sentence = sentence[cut:].strip()
                if sentence:
                    out.append(sentence)
    return out


def _tail(text: str, overlap: int) -> str:
    if overlap <= 0 or len(text) <= overlap:
        return text if overlap > 0 else ""
    tail = text[-overlap:]
    space = tail.find(" ")
    return tail[space + 1:] if 0 <= space < len(tail) - 1 else tail


def chunk_pages(pages: list[tuple[int | None, str]], size: int = 1200, overlap: int = 200) -> list[Chunk]:
    if overlap >= size:
        raise ValueError("overlap must be smaller than size")
    chunks: list[Chunk] = []
    for page_number, text in pages:
        current = ""
        for piece in _pieces(text, size):
            joiner = "\n" if current else ""
            if len(current) + len(joiner) + len(piece) <= size:
                current += joiner + piece
                continue
            if current:
                chunks.append(Chunk(len(chunks), page_number, current))
                carry = _tail(current, overlap)
                current = (carry + "\n" + piece) if carry and len(carry) + 1 + len(piece) <= size else piece
            else:
                current = piece
        if current.strip():
            chunks.append(Chunk(len(chunks), page_number, current))
    return chunks
