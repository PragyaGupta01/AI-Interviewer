"""Parse untrusted resume text into a structured candidate profile."""
from __future__ import annotations

import datetime as dt
import re

from backend.config import settings
from backend.modules.security import injection
from backend.modules.security.events import security_log
from backend.modules.security.privacy import redact_pii
from backend.modules.skills.taxonomy import category_of, find_skills
from backend.schemas.models import (
    CandidateProfile, EvidenceSnippet, ExperienceRecord, Project, SkillEvidence,
)

_HEADERS = {
    "personal information": "personal", "personal details": "personal",
    "contact information": "personal", "contact": "personal",
    "skills": "skills", "technical skills": "skills", "key skills": "skills",
    "technical expertise": "skills", "skill set": "skills", "tech stack": "skills",
    "core competencies": "skills", "technical proficiencies": "skills",
    "programming languages": "skills", "frameworks and libraries": "skills",
    "databases": "skills", "tools and technologies": "skills",
    "projects": "projects", "selected projects": "projects", "academic projects": "projects",
    "personal projects": "projects", "project": "projects",
    "experience": "experience", "work experience": "experience",
    "professional experience": "experience", "employment history": "experience",
    "work history": "experience", "professional background": "experience",
    "internships": "internships", "internship": "internships",
    "internship experience": "internships",
    "education": "education", "academics": "education", "academic background": "education",
    "certifications": "certifications", "certificates": "certifications", "licenses": "certifications",
    "achievements": "achievements", "awards": "achievements", "accomplishments": "achievements",
    "coursework": "coursework", "relevant coursework": "coursework", "courses": "coursework",
    "summary": "summary", "objective": "summary", "profile": "summary", "about": "summary",
}
_BULLET = re.compile(r"^\s*([-•*–·▪●◦]|\d+[.)])\s+")
_DEGREE = re.compile(
    r"(B\.?\s?Tech|B\.?\s?E\b\.?|B\.?\s?Sc|B\.?\s?C\.?A|M\.?\s?Tech|M\.?\s?Sc|"
    r"M\.?\s?C\.?A|MBA|Bachelor[^,\n|]*|Master[^,\n|]*|Ph\.?D)", re.I
)
_INSTITUTION = re.compile(r"(University|Institute|College|School|IIT|NIT|IIIT)", re.I)
_ACADEMIC_RESULT = re.compile(
    r"\b(?:CGPA|GPA)\s*[:=-]?\s*\d+(?:\.\d+)?(?:\s*/\s*\d+(?:\.\d+)?)?"
    r"|\b\d+(?:\.\d+)?\s*%\s*(?:marks|aggregate|score)?", re.I
)
_ACHIEVEMENT_ACTION = re.compile(
    r"\b(solved|built|implemented|developed|ranked|achieved|earned|won|contributed)\b", re.I
)
_QUANTIFIED_ACHIEVEMENT = re.compile(
    r"\b\d[\d,]*\+?\s+(?:problems|issues|users|projects|contributions|stars|contests)\b"
    r"|\b[1-5]\s*[- ]star\b|\btop\s+\d+\s*%", re.I
)
_EXPERIENCE_DATE = re.compile(
    r"\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+20\d{2}\b|\b20\d{2}\s*[-–]\s*(?:20\d{2}|present)\b",
    re.I,
)


def _normalize_header(line: str) -> str:
    return re.sub(r"[^a-z ]", "", line.lower()).strip()


def _header_of(line: str) -> str | None:
    if len(line) <= 50:
        return _HEADERS.get(_normalize_header(line.strip(" :|-")))
    return None


def _split_sections(text: str) -> tuple[dict[str, list[str]], list[str]]:
    sections: dict[str, list[str]] = {}
    preamble: list[str] = []
    current: str | None = None
    for raw in text.replace("\f", "\n").replace("\t", " ").splitlines():
        line = raw.strip()
        if not line:
            continue
        header = _header_of(line)
        remainder = ""
        if header is None:
            inline = re.match(r"^([A-Za-z][A-Za-z &/()\-]{1,48})\s*[:\-]\s*(.+)$", line)
            if inline:
                header = _header_of(inline.group(1))
                remainder = inline.group(2).strip() if header else ""
        if header:
            current = header
            sections.setdefault(header, [])
            if remainder:
                sections[header].append(remainder)
            continue
        (sections.setdefault(current, []) if current else preamble).append(line)
    return sections, preamble


def _guess_name(preamble: list[str], personal: list[str] | None = None) -> str:
    for line in personal or []:
        labelled = re.match(r"^(?:full\s+)?name\s*[:\-]\s*(.+)$", line, re.I)
        if labelled:
            return labelled.group(1).strip()
    for line in preamble[:6]:
        labelled = re.match(r"^(?:full\s+)?name\s*[:\-]\s*(.+)$", line, re.I)
        if labelled:
            return labelled.group(1).strip()
        if any(token in line for token in ("[EMAIL]", "[PHONE]", "[URL]", "[ADDRESS]", injection.PLACEHOLDER)):
            continue
        words = line.split()
        if 1 <= len(words) <= 5 and re.fullmatch(r"[A-Za-z .'-]+", line):
            return line.title() if line.isupper() else line
    return "Candidate"


def _parse_projects(lines: list[str]) -> list[Project]:
    projects: list[Project] = []
    cur: Project | None = None
    for line in lines:
        is_bullet = bool(_BULLET.match(line))
        text = _BULLET.sub("", line).strip()
        if not text:
            continue
        if re.match(r"^(technologies|tech stack|tools used|features|description|built with)\s*:", text, re.I):
            if cur is None:
                cur = Project(title="Project")
                projects.append(cur)
            cur.description = (cur.description + " " + text).strip()
        elif not is_bullet and len(text) <= 80 and (
            cur is None or (
                not re.search(r"[.!?]$", text) and len(text.split()) <= 9
                and not re.match(
                    r"^(developed|built|created|implemented|designed|worked|used|integrated|deployed|responsible)\b",
                    text, re.I,
                )
            )
        ):
            cur = Project(title=text)
            projects.append(cur)
        else:
            if cur is None:
                cur = Project(title=text[:60])
                projects.append(cur)
            cur.description = (cur.description + " " + text).strip()
    return projects


def _normalize_experience(sections: dict[str, list[str]]) -> list[ExperienceRecord]:
    records: list[ExperienceRecord] = []
    seen: set[str] = set()
    for section in ("experience", "internships"):
        in_internship_entry = section == "internships"
        for raw_line in sections.get(section, []):
            line = _BULLET.sub("", raw_line).strip()
            if not line:
                continue
            if section == "internships":
                in_internship_entry = True
            elif "intern" in line.lower():
                in_internship_entry = True
            elif not _BULLET.match(raw_line) and not _EXPERIENCE_DATE.search(line):
                in_internship_entry = False
            key = line.casefold()
            if key in seen:
                existing = next(record for record in records if record.text.casefold() == key)
                existing.is_internship = existing.is_internship or in_internship_entry
                continue
            seen.add(key)
            records.append(ExperienceRecord(
                text=line,
                source="internship" if section == "internships" else "experience",
                is_internship=in_internship_entry,
            ))
    return records


def _evidence_strength(section: str, line: str) -> str:
    if section in ("projects", "experience", "internships"):
        return "strong"
    if section == "achievements" and (
        _ACHIEVEMENT_ACTION.search(line) or _QUANTIFIED_ACHIEVEMENT.search(line)
    ):
        return "strong"
    return "partial"


def _extract_skill_evidence(
    sections: dict[str, list[str]],
    projects: list[Project],
    experience_records: list[ExperienceRecord],
) -> list[SkillEvidence]:
    # Summary text is never evidence. Education contributes only to the explicit
    # education concept, never to technical abilities or open-source claims.
    source_sections = {
        "skills": "skills",
        "projects": "project",
        "experience": "experience",
        "internships": "internship",
        "certifications": "certification",
        "achievements": "achievement",
        "coursework": "coursework",
    }
    matches: dict[str, list[EvidenceSnippet]] = {}

    def add(name: str, source: str, text: str, strength: str,
            project: str | None = None) -> None:
        item = EvidenceSnippet(source=source, text=text[:400], project=project, strength=strength)
        records = matches.setdefault(name, [])
        if item not in records:
            records.append(item)

    for section, source in source_sections.items():
        for raw_line in sections.get(section, []):
            line = _BULLET.sub("", raw_line).strip()
            strength = _evidence_strength(section, line)
            project_name = next(
                (project.title for project in projects
                 if line == project.title or line in project.description),
                None,
            ) if section == "projects" else None
            for name in find_skills(line):
                add(name, source, line, strength, project_name)

    for line in sections.get("education", []):
        if any(term in line.lower() for term in (
            "computer science", "computer engineering", "information technology",
            "b.tech", "b.e.", "b.sc", "bachelor of science",
        )):
            add("Computer Science Education", "education", line, "strong")

    for record in experience_records:
        if record.is_internship:
            add("Internship Experience", record.source, record.text, "strong")
    for project in projects:
        add("Personal Projects", "project",
            f"{project.title}: {project.description}".strip(": "), "strong", project.title)

    result = []
    for name, evidence_items in matches.items():
        result.append(SkillEvidence(
            name=name,
            category=category_of(name),
            evidence_items=evidence_items,
        ))
    return result


def analyze_resume(raw_text: str, session_id: str = "-") -> CandidateProfile:
    if not raw_text or not raw_text.strip():
        raise ValueError("Resume is empty.")
    redacted, n_pii = redact_pii(raw_text)
    report = injection.scan(redacted, settings.max_text_chars)
    flags = []
    if report.detected:
        flags.append(report.summary())
        security_log.add(session_id, "resume", "prompt_injection", report.summary(), "sanitized")
    text = report.sanitized_text.replace(injection.PLACEHOLDER, "")
    sections, preamble = _split_sections(text)
    projects = _parse_projects(sections.get("projects", []))
    experience_records = _normalize_experience(sections)
    skills = _extract_skill_evidence(sections, projects, experience_records)
    for project in projects:
        project.skills = list(dict.fromkeys(
            evidence.name for evidence in skills
            if evidence.name != "Personal Projects"
            and any(item.source == "project" and item.project == project.title
                    for item in evidence.evidence_items)
        ))
    grouped: dict[str, list[str]] = {}
    for skill in skills:
        group = skill.category.replace("_", " ").title()
        grouped.setdefault(group, []).append(skill.name)
    edu = sections.get("education", [])
    joined_education = " ".join(edu)
    degree = _DEGREE.search(joined_education)
    year = re.findall(r"\b20\d{2}\b", joined_education)
    graduation_years = [int(value) for value in year if int(value) <= dt.date.today().year + 6]
    academic_results: list[str] = []
    for line in edu:
        academic_results.extend(match.group(0).strip() for match in _ACADEMIC_RESULT.finditer(line))
    return CandidateProfile(
        name=_guess_name(preamble, sections.get("personal", [])),
        education=edu,
        degree=degree.group(0) if degree else None,
        college=next((line for line in edu if _INSTITUTION.search(line)), None),
        graduation_year=max(graduation_years) if graduation_years else None,
        academic_performance=list(dict.fromkeys(academic_results)),
        skill_groups={key: list(dict.fromkeys(values)) for key, values in grouped.items()},
        skills=skills,
        projects=projects,
        experience_records=experience_records,
        certifications=sections.get("certifications", []),
        achievements=sections.get("achievements", []),
        coursework=sections.get("coursework", []),
        pii_redactions=n_pii,
        security_flags=flags,
    )
