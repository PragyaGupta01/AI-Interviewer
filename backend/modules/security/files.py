"""Secure handling of untrusted uploaded files.

Principles: never execute, never render as HTML, never trust the extension or the client MIME type,
process in memory (no temp file with a user-controlled name), cap sizes (incl. decompression), discard the
raw bytes immediately after text extraction.
"""
from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from typing import Callable, Optional

from backend.config import settings


class FileRejected(ValueError):
    """Raised for any upload we refuse. The message is safe to show to the user."""


# ---- malware-scanning integration point -------------------------------------------------------------------------
# Plug in ClamAV / a cloud scanning API here. It receives raw bytes and must return (is_clean, detail).
MalwareScanner = Callable[[bytes], tuple[bool, str]]
_scanner: Optional[MalwareScanner] = None


def register_malware_scanner(fn: Optional[MalwareScanner]) -> None:
    global _scanner
    _scanner = fn


def sanitize_filename(name: str) -> str:
    name = unicodedata.normalize("NFKC", name or "upload")
    name = name.replace("\\", "/").split("/")[-1]          # strip any path components
    name = re.sub(r"[^A-Za-z0-9._ -]", "_", name).strip(" .")
    return (name or "upload")[:80]


def _ext(name: str) -> str:
    m = re.search(r"(\.[A-Za-z0-9]+)$", name)
    return m.group(1).lower() if m else ""


def detect_type(data: bytes) -> str:
    """Sniff by magic bytes, ignoring the client-supplied extension and MIME."""
    if data.startswith(b"%PDF-"):
        return "pdf"
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if "word/document.xml" in z.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            return "unknown"
        return "unknown"
    if b"\x00" in data[:4096]:
        return "unknown"  # binary content pretending to be text
    try:
        data[:4096].decode("utf-8")
        return "txt"
    except UnicodeDecodeError:
        try:
            data[:4096].decode("latin-1")
            return "txt" if all(c >= 9 for c in data[:512]) else "unknown"
        except UnicodeDecodeError:
            return "unknown"


def validate_upload(filename: str, data: bytes) -> tuple[str, str]:
    """Returns (safe_filename, detected_type) or raises FileRejected."""
    safe = sanitize_filename(filename)
    ext = _ext(safe)
    if not data:
        raise FileRejected("The uploaded file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise FileRejected(f"File too large (limit {settings.max_upload_bytes // (1024 * 1024)} MB).")
    if ext not in settings.allowed_extensions:
        raise FileRejected("Unsupported file type. Please upload a PDF, DOCX or TXT file.")
    kind = detect_type(data)
    if kind == "unknown":
        raise FileRejected("File content is not a valid PDF, DOCX or text file.")
    if f".{kind}" != ext:
        raise FileRejected("File extension does not match its actual content.")
    if _scanner is not None:
        clean, detail = _scanner(data)
        if not clean:
            raise FileRejected(f"File failed the malware scan: {detail}")
    return safe, kind


def extract_text(filename: str, data: bytes) -> str:
    _, kind = validate_upload(filename, data)
    try:
        if kind == "pdf":
            from pypdf import PdfReader
            pages = []
            for page in PdfReader(io.BytesIO(data)).pages[:15]:
                try:
                    page_text = page.extract_text(extraction_mode="layout")
                except TypeError:
                    page_text = page.extract_text()
                pages.append(page_text or "")
            text = "\n".join(pages)
        elif kind == "docx":
            from docx import Document
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if sum(i.file_size for i in z.infolist()) > 20 * 1024 * 1024:
                    raise FileRejected("Document expands to an unsafe size.")
            d = Document(io.BytesIO(data))
            text = "\n".join([p.text for p in d.paragraphs] +
                             [c.text for t in d.tables for r in t.rows for c in r.cells])
        else:
            text = data.decode("utf-8", errors="replace")
    except FileRejected:
        raise
    except Exception:
        raise FileRejected("Could not read this file. It may be malformed or encrypted.")
    if not text.strip():
        raise FileRejected("No readable text found (scanned PDFs are not supported).")
    return text[: settings.max_text_chars]
