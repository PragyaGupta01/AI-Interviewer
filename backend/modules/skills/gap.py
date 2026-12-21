"""Match requirements against normalized resume evidence and derive all outputs from that state."""
from __future__ import annotations

from backend.config import settings
from backend.modules.skills.taxonomy import canonical_requirement

_TIER_WEIGHTS = {"must_have": 0.60, "preferred": 0.30, "nice_to_have": 0.10}
_TIER_RANK = {"must_have": 3, "preferred": 2, "nice_to_have": 1}
_STATUS_POINTS = {"strong": 1.0, "partial": 0.6, "missing": 0.0}
_TIER_LABELS = {
    "must_have": "must-have",
    "preferred": "preferred",
    "nice_to_have": "nice-to-have",
}


def _unique_requirements(job):
    unique = {}
    for requirement in job.requirements:
        canonical = canonical_requirement(requirement.skill)
        key = canonical.casefold()
        previous = unique.get(key)
        if previous is None or _TIER_RANK.get(requirement.tier, 0) > _TIER_RANK.get(previous[0].tier, 0):
            unique[key] = (requirement, canonical)
    return list(unique.values())


def _source_description(evidence_item) -> str:
    source = evidence_item.source.replace("_", " ")
    if evidence_item.project:
        return f"{source} evidence in {evidence_item.project}"
    return f"{source} evidence"


def _explanation(skill: str, tier: str, status: str, evidence_items) -> str:
    tier_label = _TIER_LABELS.get(tier, tier.replace("_", "-"))
    if status == "missing":
        return f"{skill} is a {tier_label} skill, but no supporting evidence was detected in the parsed resume."

    sources = list(dict.fromkeys(_source_description(item) for item in evidence_items))
    source_summary = "; ".join(sources[:4])
    strongest = next((item for item in evidence_items if item.strength == "strong"), evidence_items[0])
    if status == "strong":
        return (
            f"{skill} is a {tier_label} skill and is strongly supported by {source_summary}. "
            f"The resume states: “{strongest.text}”"
        )
    return (
        f"{skill} is present in the resume through {source_summary}, but the evidence is limited "
        "to skills, coursework, certification, or general mentions; direct applied evidence is limited."
    )


def _learning_action(skill: str, strength: str) -> str:
    action_by_skill = {
        "DSA": "Practice data structures and algorithms on coding problems, track solved problems, and document the approaches used.",
        "Problem Solving": "Work through progressively harder problems and record the problem, approach, and outcome.",
        "OOP": "Build or document a small project demonstrating classes, inheritance, encapsulation, and polymorphism.",
        "Containerization": "Dockerize a small application, define its services with Docker Compose, and document how to run it.",
        "Version Control": "Use Git and a hosted repository for a small project, including branches and a reviewed pull request.",
        "NoSQL": "Build a small data-backed feature using MongoDB or another NoSQL database and explain its data model.",
        "SQL": "Model a small relational dataset and demonstrate joins, constraints, and parameterized queries.",
        "React": "Build and deploy an accessible React interface; document its components and state handling.",
        "JavaScript": "Create a feature using modern JavaScript and explain its asynchronous and error-handling choices.",
        "Node.js": "Build a Node.js service with validated REST endpoints and tests.",
        "REST APIs": "Implement and test a REST API, including input validation, status codes, and API documentation.",
        "Git": "Practice a feature branch, focused commits, a pull request, and resolving a merge conflict.",
        "Open Source": "Choose a public repository and make a documented, verifiable contribution.",
        "Machine Learning": "Train and evaluate a model with held-out data and report appropriate metrics.",
        "Docker": "Containerize a small service and document how to build and run it reproducibly.",
        "Cloud Computing": "Deploy a small service to one cloud provider and document the architecture and cost controls.",
    }
    action = action_by_skill.get(
        skill,
        f"Complete a small role-relevant exercise using {skill}, then document the implementation and what you learned.",
    )
    if strength == "partial":
        return f"Strengthen the existing evidence: {action}"
    return action


def analyze_gap(profile, job) -> dict:
    # CandidateProfile.skills is the canonical evidence inventory. Matching,
    # explanation and recommendations all consume the same record.
    evidence_by_skill = {item.name.casefold(): item for item in profile.skills}
    requirements = _unique_requirements(job)
    tier_counts = {}
    for requirement, _ in requirements:
        if requirement.tier in _TIER_WEIGHTS:
            tier_counts[requirement.tier] = tier_counts.get(requirement.tier, 0) + 1
    active_weight = sum(_TIER_WEIGHTS[tier] for tier in tier_counts)

    items = []
    for requirement, canonical in requirements:
        normalized = evidence_by_skill.get(canonical.casefold())
        evidence_items = normalized.evidence_items if normalized else []
        status = normalized.evidence_strength if normalized and normalized.detected else "missing"
        evidence_score = normalized.confidence if normalized else 0.0
        points = _STATUS_POINTS[status]
        tier = requirement.tier
        score_weight = (
            _TIER_WEIGHTS[tier] / tier_counts[tier] / active_weight
            if tier in tier_counts and active_weight else 0.0
        )
        explanation = _explanation(canonical, tier, status, evidence_items)
        recommendation = _learning_action(canonical, status) if status != "strong" else ""
        serialized_evidence = [item.model_dump() for item in evidence_items]
        items.append({
            "skill": canonical,
            "canonical_skill": canonical,
            "importance": _TIER_LABELS.get(tier, tier),
            "importance_level": requirement.importance,
            "tier": tier,
            "required": requirement.required,
            "detected": bool(evidence_items),
            "status": status,
            "confidence": evidence_score,
            "evidence_score": evidence_score,
            "evidence_strength": {"strong": "Strong", "partial": "Partial",
                                  "missing": "Not detected"}[status],
            "evidence_items": serialized_evidence,
            "evidence": " | ".join(item.text for item in evidence_items),
            "evidence_source": ", ".join(dict.fromkeys(item.source for item in evidence_items)),
            "match_percentage": round(points * 100),
            "reason": explanation,
            "explanation": explanation,
            "recommendation": recommendation,
            "weight": settings.tier_weights.get(tier, 0.0),
            "score_weight": score_weight,
            "points": points,
        })

    fit = round(100 * sum(item["score_weight"] * item["points"] for item in items)) if items else 0
    focus = [
        item for item in items
        if item["status"] in ("missing", "partial")
        and item["tier"] in ("must_have", "preferred")
    ]
    focus.sort(key=lambda item: (
        -_TIER_RANK.get(item["tier"], 0),
        0 if item["status"] == "missing" else 1,
        item["skill"].casefold(),
    ))
    matched_count = sum(item["detected"] for item in items)
    critical_missing = [
        item["skill"] for item in items
        if item["status"] == "missing" and item["tier"] == "must_have"
    ]
    technologies_to_learn = list(dict.fromkeys(item["skill"] for item in focus))
    recommendations = {
        "recommended_project": (
            f"Build a role-relevant project that demonstrates {', '.join(technologies_to_learn[:3])}."
            if technologies_to_learn else "No priority skill gaps detected; continue documenting applied evidence in existing work."
        ),
        "technologies_to_learn": technologies_to_learn,
        "next_steps": [
            f"{item['skill']}: {item['recommendation']}" for item in focus[:5]
        ] or ["No priority skill gaps detected. Continue documenting concrete outcomes for skills already demonstrated."],
    }
    return {
        "title": job.title,
        "items": items,
        "technical_fit": fit,
        "required_skill_count": sum(item["tier"] == "must_have" for item in items),
        "matched_skill_count": matched_count,
        "missing_skill_count": sum(not item["detected"] for item in items),
        "critical_missing": critical_missing,
        "skills_to_focus": focus,
        "recommendations": recommendations,
        "explanation": (
            "Resume match = sum(normalized skill match weight × evidence score) × 100. "
            "Must-have skills share 60% of the score, preferred skills 30%, and nice-to-have skills 10%; "
            "each tier's share is divided evenly across its distinct skills and active tier shares are "
            "renormalized when a tier is absent. Evidence scores: strong 1.0, partial 0.6, not detected 0.0. "
            "Missing means no supporting evidence was found in the parsed resume. This is a resume-evidence "
            "match, not interview performance."
        ),
    }
