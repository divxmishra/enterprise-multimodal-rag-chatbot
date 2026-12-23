"""Upload validation: extension allow-list plus file-signature (magic byte) checks.

This is NOT a virus scan (see CLAUDE.md §25.6). It makes sure a file really is the type it claims
to be, rejects archives that are not real DOCX files, and guards against zip bombs.
"""
import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass


class FileValidationError(ValueError):
    pass


@dataclass(frozen=True)
class FileKind:
    file_type: str
    mime_type: str
    needs_ai: bool  # OCR / transcription through Gemini


KINDS: dict[str, FileKind] = {
    "pdf": FileKind("pdf", "application/pdf", False),
    "docx": FileKind("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", False),
    "csv": FileKind("csv", "text/csv", False),
    "txt": FileKind("txt", "text/plain", False),
    "png": FileKind("png", "image/png", True),
    "jpg": FileKind("jpg", "image/jpeg", True),
    "wav": FileKind("wav", "audio/wav", True),
    "mp3": FileKind("mp3", "audio/mpeg", True),
    "m4a": FileKind("m4a", "audio/mp4", True),
}
EXTENSIONS = {"jpeg": "jpg", **{k: k for k in KINDS}}

MAX_DOCX_UNCOMPRESSED = 200 * 1024 * 1024
MAX_DOCX_RATIO = 100


def sanitize_filename(name: str | None) -> str:
    name = (name or "").replace("\\", "/").split("/")[-1]
    name = unicodedata.normalize("NFKC", name)
    name = "".join(ch for ch in name if ch.isprintable() and ch not in '<>:"|?*')
    name = re.sub(r"\s+", " ", name).strip(" .")
    return name[:200] or "document"


def extension_of(filename: str) -> str:
    if "." not in filename:
        raise FileValidationError("The file has no extension. Allowed: " + allowed_list())
    ext = filename.rsplit(".", 1)[1].lower()
    if ext not in EXTENSIONS:
        raise FileValidationError(f"File type .{ext} is not allowed. Allowed: " + allowed_list())
    return EXTENSIONS[ext]


def allowed_list() -> str:
    return ", ".join(sorted({"." + e for e in EXTENSIONS}))


def _is_text(data: bytes) -> bool:
    if b"\x00" in data[:65536]:
        return False
    try:
        data.decode("utf-8-sig")
        return True
    except UnicodeDecodeError:
        # Accept common single-byte encodings only if most bytes are printable.
        sample = data[:65536]
        printable = sum(32 <= b < 127 or b in (9, 10, 13) or b >= 160 for b in sample)
        return printable / max(len(sample), 1) > 0.95


def _check_docx(data: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = set(zf.namelist())
            if "word/document.xml" not in names or "[Content_Types].xml" not in names:
                raise FileValidationError("The file is a ZIP archive but not a Word document")
            total = 0
            for info in zf.infolist():
                total += info.file_size
                if info.compress_size and info.file_size / info.compress_size > MAX_DOCX_RATIO and info.file_size > 10_000_000:
                    raise FileValidationError("The Word document looks like a compression bomb")
            if total > MAX_DOCX_UNCOMPRESSED:
                raise FileValidationError("The Word document expands to an unsafe size")
            if any(n.lower().endswith("vbaproject.bin") for n in names):
                raise FileValidationError("Word documents with macros are not allowed")
    except zipfile.BadZipFile as exc:
        raise FileValidationError("The Word document is corrupted") from exc


def _signature_ok(file_type: str, data: bytes) -> bool:
    head = data[:16]
    if file_type == "pdf":
        return b"%PDF-" in data[:1024]
    if file_type == "png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if file_type == "jpg":
        return head.startswith(b"\xff\xd8\xff")
    if file_type == "wav":
        return head[:4] == b"RIFF" and head[8:12] == b"WAVE"
    if file_type == "mp3":
        return head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0)
    if file_type == "m4a":
        return head[4:8] == b"ftyp"
    if file_type == "docx":
        return head.startswith(b"PK\x03\x04")
    if file_type in ("csv", "txt"):
        return _is_text(data)
    return False


def validate_upload(filename: str, data: bytes, max_bytes: int) -> FileKind:
    if not data:
        raise FileValidationError("The file is empty")
    if len(data) > max_bytes:
        raise FileValidationError(f"The file is larger than {max_bytes // (1024 * 1024)} MB")
    file_type = extension_of(filename)
    if not _signature_ok(file_type, data):
        raise FileValidationError(f"The file content does not match the .{file_type} file type")
    if file_type == "docx":
        _check_docx(data)
    return KINDS[file_type]
