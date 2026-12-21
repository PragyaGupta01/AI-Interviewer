"""PII minimisation: strip contact details before anything is stored or sent to an LLM."""
from __future__ import annotations

import re

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?<!\d)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3,5}\)?[\s.-]?)\d{3,4}[\s.-]?\d{3,4}(?!\d)")
_URL = re.compile(r"https?://\S+|(?:linkedin|github)\.com/\S+", re.I)
_ADDRESS = re.compile(r"\b\d{1,5}\s+[A-Za-z0-9 .]{3,30}\s(?:Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Nagar|Colony)\b[^\n]*", re.I)


def redact_pii(text: str) -> tuple[str, int]:
    count = 0
    for rx, token in ((_EMAIL, "[EMAIL]"), (_URL, "[URL]"), (_ADDRESS, "[ADDRESS]"), (_PHONE, "[PHONE]")):
        text, n = rx.subn(token, text)
        count += n
    return text, count