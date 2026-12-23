"""Unit tests: chunking, file signatures, sensitive-data detection."""
import pytest

from backend.services.chunker import chunk_pages
from backend.services.file_validation import FileValidationError, sanitize_filename, validate_upload
from backend.services.sensitive_detector import detect, mask


def test_short_text_is_one_chunk():
    chunks = chunk_pages([(None, "Hello world.")], size=100, overlap=10)
    assert len(chunks) == 1 and chunks[0].content == "Hello world."


def test_chunks_respect_size_and_pages():
    text = "\n\n".join(f"Paragraph {i} " + "word " * 40 for i in range(10))
    chunks = chunk_pages([(1, text), (2, "Second page text.")], size=300, overlap=50)
    assert all(len(c.content) <= 300 for c in chunks)
    assert chunks[-1].page_number == 2 and chunks[-1].content == "Second page text."
    assert [c.index for c in chunks] == list(range(len(chunks)))
    assert all("Second page" not in c.content for c in chunks if c.page_number == 1)


def test_overlap_carries_context():
    text = " ".join(f"s{i}." for i in range(400))
    chunks = chunk_pages([(None, text)], size=200, overlap=40)
    assert len(chunks) > 2
    tail = chunks[0].content[-20:].split()[-1]
    assert tail in chunks[1].content


def test_long_word_is_hard_split():
    chunks = chunk_pages([(None, "x" * 1000)], size=300, overlap=0)
    assert all(len(c.content) <= 300 for c in chunks) and "".join(c.content for c in chunks) == "x" * 1000


def test_overlap_must_be_smaller():
    with pytest.raises(ValueError):
        chunk_pages([(None, "a")], size=10, overlap=10)


def test_sanitize_filename():
    assert sanitize_filename("..\\..\\win\\evil<>.txt") == "evil.txt"
    assert sanitize_filename("") == "document"


def test_extension_case_and_jpeg_alias():
    assert validate_upload("PHOTO.JPEG", b"\xff\xd8\xff\xe0rest", 10_000).file_type == "jpg"


def test_signature_mismatch():
    with pytest.raises(FileValidationError):
        validate_upload("a.wav", b"RIFF0000AVI LIST", 10_000)


def test_sensitive_detection_and_masking():
    text = "Card 4111-1111-1111-1111, not card 1234 5678 9012 3456, key AKIAABCDEFGHIJKLMNOP, password: hunter22"
    found = detect(text)
    assert found["credit_card"] == 1 and found["api_key"] == 1 and found["password"] == 1
    masked = mask(text)
    assert "4111" not in masked and "AKIA" not in masked and "hunter22" not in masked
    assert "[REDACTED CREDIT_CARD]" in masked


def test_email_is_detected_but_not_masked():
    assert detect("write to hr@example.com")["email"] == 1
    assert mask("write to hr@example.com") == "write to hr@example.com"
