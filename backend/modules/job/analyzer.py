"""Job Description Analyzer: untrusted JD text -> structured JobProfile with must-have / preferred / nice-to-have."""
from __future__ import annotations

import re

from backend.config import settings
from backend.modules.security import injection
from backend.modules.security.events import security_log
from backend.modules.skills.taxonomy import category_of, find_skills
from backend.schemas.models import JobProfile, Requirement

_SECTION_KEYS = [
    (re.compile(r"^(requirements?|required( skills| qualifications)?|must[- ]haves?|minimum qualifications?|what you('|’)ll need|qualifications?|what we('|’)re looking for)\b", re.I), "must_have"),
    (re.compile(r"^(preferred( skills| qualifications)?|good to have|desired|bonus|plus points?|nice[- ]to[- ]haves?|preferred)\b", re.I), "preferred"),
    (re.compile(r"^(responsibilit|what you('|’)ll do|role|duties|about the (role|job))", re.I), "responsibilities"),
    (re.compile(r"^(about (us|the company)|benefits|perks|who we are)", re.I), "ignore"),
]
_NICE = re.compile(r"\b(nice[- ]to[- ]have|bonus|a plus|is a plus|good to have|would be great|not required|optional)\b", re.I)
_PREFERRED = re.compile(r"\b(preferred|desirable|familiarity|exposure to|ideally)\b", re.I)
_MUST = re.compile(r"\b(must|required|mandatory|essential|strong (?:knowledge|understanding|experience)|proficien\w+|hands-on|solid)\b", re.I)
_BULLET = re.compile(r"^\s*([-•*–·▪●◦]|\d+[.)])\s+")
_RANK = {"must_have": 3, "preferred": 2, "nice_to_have": 1}


def _section_for(line: str) -> str | None:
    stripped = line.strip().rstrip(":")
    if len(stripped) > 60:
        return None
    for rx, name in _SECTION_KEYS:
        if rx.search(stripped):
            return name
    return None


def _tier_for_line(line: str, section: str | None) -> str:
    if _NICE.search(line):
        return "nice_to_have"
    if _PREFERRED.search(line) and not _MUST.search(line):
        return "preferred"
    if section == "preferred":
        return "preferred"
    return "must_have"  # requirements / responsibilities / unsectioned text default to must-have


def analyze_job(raw_text: str, session_id: str = "-") -> JobProfile:
    if not raw_text or not raw_text.strip():
        raise ValueError("Job description is empty.")
    report = injection.scan(raw_text, settings.max_text_chars)
    flags: list[str] = []
    if report.truncated:
        flags.append("Job description was truncated to the maximum allowed length.")
    if report.detected:
        flags.append(report.summary())
        security_log.add(session_id, "job_description", "prompt_injection", report.summary(), "sanitized")

    text = report.sanitized_text
    reqs: dict[str, Requirement] = {}
    responsibilities: list[str] = []
    section: str | None = None
    title = None

    for raw in text.split("\n"):
        line = raw.strip()
        if not line or injection.PLACEHOLDER in line:
            continue
        if title is None:
            m = re.match(r"(?:job title|position|role)\s*[:\-]\s*(.+)", line, re.I)
            title = m.group(1).strip() if m else (line if len(line) <= 70 and not _section_for(line) else None)
        sec = _section_for(line)
        if sec is not None:
            section = sec
            continue
        if section == "ignore":
            continue
        clean = _BULLET.sub("", line)
        if section == "responsibilities":
            responsibilities.append(clean)
        tier = _tier_for_line(clean, section)
        for skill in find_skills(clean):
            old = reqs.get(skill)
            if old is None or _RANK[tier] > _RANK[old.tier]:
                reqs[skill] = Requirement(
                    skill=skill, category=category_of(skill), tier=tier, required=tier == "must_have",
                    importance={"must_have": "high", "preferred": "medium"}.get(tier, "low"), evidence=clean[:200])
    years = re.search(r"(\d+)\+?\s*(?:years|yrs)", text, re.I)
    return JobProfile(title=title or "Software Engineer", requirements=list(reqs.values()),
                      responsibilities=responsibilities, security_flags=flags,
                      min_years_experience=float(years.group(1)) if years else None,
                      communication_required="communicat" in text.lower())
