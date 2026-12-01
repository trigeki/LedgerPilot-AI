"""Upload handling: size limits, content sniffing (not trusting extensions or
client MIME types), random storage names, and text extraction."""

from __future__ import annotations

import hashlib
import io
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import LimitReachedError

MAX_PDF_PAGES = 50


class UploadRejected(ValueError):
    pass


@dataclass
class SniffedFile:
    kind: str  # pdf | image | csv | text
    mime: str
    text: str | None


def safe_filename(name: str | None) -> str:
    base = Path(name or "upload").name
    base = re.sub(r"[^A-Za-z0-9._ -]", "_", base).strip(" .") or "upload"
    return base[:120]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sniff(data: bytes, filename: str) -> SniffedFile:
    if not data:
        raise UploadRejected("file is empty")
    if data.startswith(b"%PDF-"):
        return SniffedFile("pdf", "application/pdf", extract_pdf_text(data))
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return SniffedFile("image", "image/png", None)
    if data.startswith(b"\xff\xd8\xff"):
        return SniffedFile("image", "image/jpeg", None)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return SniffedFile("image", "image/webp", None)
    if b"\x00" in data[:4096]:
        raise UploadRejected("unsupported binary file type (allowed: PDF, PNG, JPEG, WEBP, CSV, TXT)")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = data.decode("latin-1")
        except UnicodeDecodeError as exc:  # pragma: no cover - latin-1 decodes everything
            raise UploadRejected("text file is not UTF-8 or Latin-1") from exc
    lower = filename.lower()
    if lower.endswith(".csv") or _looks_like_csv(text):
        return SniffedFile("csv", "text/csv", text)
    return SniffedFile("text", "text/plain", text)


def _looks_like_csv(text: str) -> bool:
    lines = [ln for ln in text.splitlines()[:5] if ln.strip()]
    if len(lines) < 2:
        return False
    counts = {ln.count(",") for ln in lines}
    return len(counts) == 1 and next(iter(counts)) >= 2 and re.search(r"date", lines[0], re.I) is not None


def extract_pdf_text(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise UploadRejected("encrypted PDFs are not supported")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise UploadRejected(f"PDF has more than {MAX_PDF_PAGES} pages")
        return "\n".join((page.extract_text() or "") for page in reader.pages).strip()
    except UploadRejected:
        raise
    except LimitReachedError as exc:
        raise UploadRejected("PDF rejected: content exceeds decompression safety limits") from exc
    except Exception as exc:  # noqa: BLE001 - untrusted input into a third-party parser
        raise UploadRejected("PDF could not be parsed (malformed or corrupted)") from exc


def store(data: bytes, upload_dir: Path, mime: str) -> str:
    ext = {"application/pdf": ".pdf", "image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp",
           "text/csv": ".csv"}.get(mime, ".txt")
    upload_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    (upload_dir / name).write_bytes(data)
    return name
