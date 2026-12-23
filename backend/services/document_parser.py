"""Turn an uploaded file into text pages plus metadata.

- PDF: text layer via pypdf; pages without enough text are OCR'd by Gemini (scanned PDFs).
- DOCX: paragraphs, headings and tables via python-docx.
- CSV: one line per row, "column: value" pairs, so every chunk carries its own context.
- TXT: decoded as UTF-8 (falling back to cp1252).
- PNG/JPG: OCR by Gemini.
- WAV/MP3/M4A: speech-to-text by Gemini.
"""
import csv
import io
import re
from dataclasses import dataclass, field

from backend.services.gemini import AIClient, AIError, AINotConfigured

MIN_CHARS_PER_PDF_PAGE = 30
MAX_CSV_ROWS = 50_000

OCR_PROMPT = (
    "Extract all readable text from this file exactly as written, preserving line breaks, headings, "
    "lists and table rows (use ' | ' between table cells). Do not summarise, translate or add commentary. "
    "If the file contains a chart, diagram or photo with no text, add one short factual line starting with "
    "'[Image description]'. If there is no readable content, reply with exactly: [NO TEXT]"
)
PDF_OCR_PROMPT = (
    "This PDF is scanned. Extract all readable text page by page, exactly as written. Before each page "
    "write a marker line '=== Page N ===' where N is the page number. Preserve line breaks and use ' | ' "
    "between table cells. Do not summarise or add commentary. If a page has no text write [NO TEXT] for it."
)
TRANSCRIBE_PROMPT = (
    "Transcribe this audio recording verbatim in its original language. Start a new paragraph when the "
    "speaker changes and prefix it with 'Speaker 1:', 'Speaker 2:' and so on when there are several speakers. "
    "Do not summarise or add commentary. If there is no speech, reply with exactly: [NO SPEECH]"
)


class ParseError(Exception):
    """The file cannot be processed; retrying will not help."""


@dataclass
class ParsedDocument:
    pages: list[tuple[int | None, str]]  # (page number or None, text)
    method: str  # text | ocr | text+ocr | transcription | structured
    metadata: dict = field(default_factory=dict)

    @property
    def text(self) -> str:
        return "\n\n".join(t for _, t in self.pages)


def _require(ai: AIClient | None) -> AIClient:
    if ai is None:
        raise AINotConfigured()
    return ai


def _clean(text: str) -> str:
    text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


async def parse_document(file_type: str, mime_type: str, data: bytes, ai: AIClient | None) -> ParsedDocument:
    if file_type == "pdf":
        return await _parse_pdf(data, ai)
    if file_type == "docx":
        return _parse_docx(data)
    if file_type == "csv":
        return _parse_csv(data)
    if file_type == "txt":
        text = _clean(_decode(data))
        return ParsedDocument([(None, text)], "text", {"word_count": len(text.split())})
    if file_type in ("png", "jpg"):
        text = _clean(await _require(ai).generate(OCR_PROMPT, media=(data, mime_type), temperature=0.0, max_tokens=8192))
        if text.strip() == "[NO TEXT]":
            text = ""
        return ParsedDocument([(None, text)], "ocr", {"word_count": len(text.split())})
    if file_type in ("wav", "mp3", "m4a"):
        text = _clean(
            await _require(ai).generate(TRANSCRIBE_PROMPT, media=(data, mime_type), temperature=0.0, max_tokens=16384)
        )
        if text.strip() == "[NO SPEECH]":
            text = ""
        return ParsedDocument([(None, text)], "transcription", {"word_count": len(text.split())})
    raise ParseError(f"Unsupported file type: {file_type}")


async def _parse_pdf(data: bytes, ai: AIClient | None) -> ParsedDocument:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                if not reader.decrypt(""):
                    raise ParseError("Password-protected PDFs are not supported")
            except Exception as exc:
                raise ParseError("Password-protected PDFs are not supported") from exc
        pages = []
        for i, page in enumerate(reader.pages, start=1):
            try:
                pages.append((i, _clean(page.extract_text() or "")))
            except Exception:
                pages.append((i, ""))
        info = reader.metadata or {}
        metadata = {
            "page_count": len(pages),
            "pdf_title": str(info.get("/Title", "") or "")[:200] or None,
            "pdf_author": str(info.get("/Author", "") or "")[:200] or None,
        }
    except ParseError:
        raise
    except (PdfReadError, Exception) as exc:
        raise ParseError("The PDF could not be read (it may be corrupted)") from exc

    weak = [n for n, t in pages if len(t) < MIN_CHARS_PER_PDF_PAGE]
    if not weak:
        metadata["word_count"] = sum(len(t.split()) for _, t in pages)
        return ParsedDocument(pages, "text", metadata)

    # Some or all pages have no text layer: OCR the PDF with Gemini and fill those pages.
    if ai is None:
        if len(weak) == len(pages):
            raise AINotConfigured()
        metadata["pages_without_text"] = weak
        metadata["word_count"] = sum(len(t.split()) for _, t in pages)
        return ParsedDocument([(n, t) for n, t in pages if t], "text", metadata)
    try:
        ocr = await ai.generate(PDF_OCR_PROMPT, media=(data, "application/pdf"), temperature=0.0, max_tokens=32768)
    except AIError:
        if len(weak) == len(pages):
            raise
        ocr = ""
    by_page = _split_pages(ocr)
    merged = []
    for n, t in pages:
        if n in weak and by_page.get(n):
            merged.append((n, by_page[n]))
        elif t:
            merged.append((n, t))
    metadata["ocr_pages"] = [n for n in weak if by_page.get(n)]
    metadata["word_count"] = sum(len(t.split()) for _, t in merged)
    method = "ocr" if len(weak) == len(pages) else "text+ocr"
    return ParsedDocument(merged, method, metadata)


def _split_pages(text: str) -> dict[int, str]:
    result: dict[int, str] = {}
    parts = re.split(r"^=== Page (\d+) ===\s*$", text or "", flags=re.MULTILINE)
    for i in range(1, len(parts) - 1, 2):
        content = _clean(parts[i + 1])
        if content and content != "[NO TEXT]":
            result[int(parts[i])] = content
    return result


def _parse_docx(data: bytes) -> ParsedDocument:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        document = docx.Document(io.BytesIO(data))
    except Exception as exc:
        raise ParseError("The Word document could not be read") from exc

    lines: list[str] = []
    tables = 0
    for block in document.element.body.iterchildren():
        tag = block.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = Paragraph(block, document)
            text = para.text.strip()
            if not text:
                continue
            style = (para.style.name if para.style is not None else "") or ""
            if style.lower().startswith("heading"):
                level = "".join(ch for ch in style if ch.isdigit()) or "1"
                lines.append("")
                lines.append("#" * min(int(level), 6) + " " + text)
            else:
                lines.append(text)
        elif tag == "tbl":
            tables += 1
            lines.append("")
            for row in Table(block, document).rows:
                cells = []
                for cell in row.cells:
                    value = " ".join(cell.text.split())
                    if not cells or cells[-1] != value:  # merged cells repeat
                        cells.append(value)
                if any(cells):
                    lines.append(" | ".join(cells))
            lines.append("")
    text = _clean("\n".join(lines))
    props = document.core_properties
    metadata = {
        "word_count": len(text.split()),
        "table_count": tables,
        "docx_title": (props.title or "")[:200] or None,
        "docx_author": (props.author or "")[:200] or None,
    }
    return ParsedDocument([(None, text)], "structured", metadata)


def _parse_csv(data: bytes) -> ParsedDocument:
    text = _decode(data)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    try:
        header = [h.strip() or f"column_{i + 1}" for i, h in enumerate(next(reader))]
    except StopIteration as exc:
        raise ParseError("The CSV file is empty") from exc
    except csv.Error as exc:
        raise ParseError("The CSV file could not be read") from exc
    lines = []
    rows = 0
    try:
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue
            rows += 1
            if rows > MAX_CSV_ROWS:
                raise ParseError(f"The CSV file has more than {MAX_CSV_ROWS} rows")
            pairs = []
            for i, cell in enumerate(row):
                cell = cell.strip()
                if cell:
                    name = header[i] if i < len(header) else f"column_{i + 1}"
                    pairs.append(f"{name}: {cell}")
            lines.append(f"Row {rows}: " + "; ".join(pairs))
    except csv.Error as exc:
        raise ParseError("The CSV file could not be read") from exc
    body = "Columns: " + ", ".join(header) + "\n" + "\n".join(lines)
    return ParsedDocument([(None, body)], "structured", {"columns": header[:100], "row_count": rows})
