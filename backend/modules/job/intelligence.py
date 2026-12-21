"""Job-title-only generalized role profiles with configured LLM enrichment."""
from backend.modules.llm.gateway import llm, LLMUnavailable
from backend.modules.skills.taxonomy import canonical_requirement, category_of
from backend.schemas.models import JobProfile, Requirement

ROLE_TEMPLATES = {
    "backend": {
        "must_have": ["Python", "REST APIs", "SQL"],
        "preferred": ["Docker", "Cloud Computing"],
        "nice_to_have": ["System Design", "Authentication", "Git"],
    },
    "frontend": {
        "must_have": ["JavaScript", "HTML", "CSS"],
        "preferred": ["React", "REST APIs"],
        "nice_to_have": ["Testing", "Git"],
    },
    "full stack": {
        "must_have": ["JavaScript", "React", "REST APIs"],
        "preferred": ["Node.js", "SQL"],
        "nice_to_have": ["Git", "Docker"],
    },
    "data scientist": {
        "must_have": ["Python", "Statistics", "Machine Learning"],
        "preferred": ["SQL", "Pandas"],
        "nice_to_have": ["Model Evaluation"],
    },
    "machine learning": {
        "must_have": ["Python", "Machine Learning", "Statistics"],
        "preferred": ["Model Evaluation", "SQL"],
        "nice_to_have": ["PyTorch", "TensorFlow"],
    },
    "devops": {
        "must_have": ["Linux", "Docker", "CI/CD"],
        "preferred": ["Cloud Computing", "Networking"],
        "nice_to_have": ["Kubernetes", "Git"],
    },
    "cybersecurity": {
        "must_have": ["Linux", "Networking", "Web Security"],
        "preferred": ["Python", "Authentication"],
        "nice_to_have": ["Cloud Computing"],
    },
    "software engineer": {
        "must_have": ["Programming Fundamentals", "DSA", "OOP"],
        "preferred": ["SQL", "Git"],
        "nice_to_have": ["Testing", "System Design"],
    },
}


def _template_for(role: str):
    low = role.lower()
    key = next((name for name in ROLE_TEMPLATES if name in low), "software engineer")
    return ROLE_TEMPLATES[key]


def _make_profile(role: str, groups: dict[str, list[str]], source: str, title: str | None = None,
                  responsibilities: list[str] | None = None) -> JobProfile:
    ranks = {"must_have": 3, "preferred": 2, "nice_to_have": 1}
    requirements = []
    seen = {}
    for tier in ("must_have", "preferred", "nice_to_have"):
        for label in groups.get(tier, []):
            canonical = canonical_requirement(label)
            key = canonical.casefold()
            if not canonical or (key in seen and ranks[seen[key]] >= ranks[tier]):
                continue
            seen[key] = tier
            requirements.append(Requirement(
                skill=canonical,
                category=category_of(canonical),
                tier=tier,
                required=tier == "must_have",
                importance={"must_have": "high", "preferred": "medium", "nice_to_have": "low"}[tier],
                evidence=f"{source}; generalized role guidance, not verified employer requirements.",
            ))
    if not requirements:
        raise ValueError("The role profile did not contain usable skills.")
    return JobProfile(
        title=title or role,
        requirements=requirements,
        responsibilities=responsibilities or [],
    )


def analyze_role(role: str, session_id="-"):
    role = (role or "").strip()
    if not role or len(role) > 120:
        raise ValueError("Enter a valid target job title (1-120 characters).")
    if llm.enabled:
        try:
            data = llm.role_profile(role)
            profile = _make_profile(
                role,
                {
                    "must_have": data["must_have"],
                    "preferred": data["preferred"],
                    "nice_to_have": data["nice_to_have"],
                },
                "Generalized AI-generated role profile",
                title=data["title"],
                responsibilities=data.get("responsibilities", []),
            )
            return profile, "LLM-generated generalized role profile"
        except (LLMUnavailable, ValueError, TypeError):
            pass

    template = _template_for(role)
    if llm.enabled:
        return (
            _make_profile(role, template, "Deterministic fallback role template"),
            "deterministic fallback (LLM unavailable)",
        )
    return (
        _make_profile(role, template, "Deterministic generalized role template"),
        "deterministic role template",
    )
