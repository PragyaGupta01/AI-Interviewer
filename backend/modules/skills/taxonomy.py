"""Canonical skill taxonomy shared by the resume analyzer, JD analyzer and gap engine.

Using ONE vocabulary on both sides is what makes the comparison deterministic and explainable.
"""
from __future__ import annotations

import re

# canonical -> (category, aliases)
TAXONOMY: dict[str, tuple[str, list[str]]] = {
    # languages
    "C++": ("programming_language", ["c++", "cpp"]),
    "C": ("programming_language", ["c programming", "c language"]),
    "Python": ("programming_language", ["python", "python3"]),
    "Java": ("programming_language", ["java", "core java"]),
    "JavaScript": ("programming_language", ["javascript", "js", "ecmascript", "es6"]),
    "HTML": ("web", ["html", "html5"]),
    "CSS": ("web", ["css", "css3", "cascading style sheets"]),
    "TypeScript": ("programming_language", ["typescript"]),
    "Go": ("programming_language", ["golang"]),
    "Rust": ("programming_language", ["rust"]),
    "C#": ("programming_language", ["c#", "csharp"]),
    "SQL": ("database", ["sql"]),
    "T-SQL": ("database", ["t-sql", "transact-sql"]),
    "PL/SQL": ("database", ["pl/sql"]),
    "MySQL": ("database", ["mysql"]),
    "PostgreSQL": ("database", ["postgresql", "postgres"]),
    "SQLite": ("database", ["sqlite"]),
    # frameworks
    "React": ("framework", ["react", "reactjs", "react.js"]),
    "Node.js": ("framework", ["node.js", "nodejs", "node"]),
    "Express": ("framework", ["express", "expressjs", "express.js"]),
    "Django": ("framework", ["django"]),
    "Flask": ("framework", ["flask"]),
    "FastAPI": ("framework", ["fastapi"]),
    "Spring Boot": ("framework", ["spring boot", "springboot", "spring"]),
    "Angular": ("framework", ["angular"]),
    "Vue": ("framework", ["vue", "vue.js", "vuejs"]),
    # databases
    "MongoDB": ("database", ["mongodb", "mongo"]),
    "Cassandra": ("database", ["cassandra"]),
    "DynamoDB": ("database", ["dynamodb", "dynamo db"]),
    "Redis": ("database", ["redis"]),
    # cloud / devops
    "AWS": ("cloud", ["aws", "amazon web services"]),
    "Azure": ("cloud", ["azure"]),
    "GCP": ("cloud", ["gcp", "google cloud"]),
    "Docker": ("devops", ["docker"]),
    "Containerization": ("devops", ["containerization", "containerization technologies", "docker", "docker compose"]),
    "Docker Compose": ("devops", ["docker compose", "docker-compose"]),
    "Kubernetes": ("devops", ["kubernetes", "k8s"]),
    "CI/CD": ("devops", ["ci/cd", "cicd", "continuous integration and continuous delivery"]),
    "GitHub Actions": ("devops", ["github actions"]),
    "Jenkins": ("devops", ["jenkins"]),
    "GitLab CI": ("devops", ["gitlab ci"]),
    "Git": ("devops", ["git"]),
    "GitHub": ("tool", ["github"]),
    "Version Control": ("devops", ["version control", "version control systems", "source control", "git", "github", "gitlab", "bitbucket"]),
    "Linux": ("devops", ["linux"]),
    "Bash": ("devops", ["bash", "bash scripting"]),
    "Unix": ("devops", ["unix"]),
    # concepts
    "DSA": ("algorithms", ["dsa", "data structures and algorithms", "data structures & algorithms",
                           "data structures", "algorithms", "leetcode"]),
    "REST APIs": ("backend", ["rest", "restful", "rest api", "rest apis", "restful api", "restful apis"]),
    "Backend Development": ("backend", ["backend development", "back-end development", "server-side development",
                                        "node.js", "express", "django", "flask", "fastapi"]),
    "Database Knowledge": ("database", ["database knowledge", "database systems", "sql", "mysql",
                                        "postgresql", "sqlite", "mongodb", "cassandra", "redis", "dynamodb"]),
    "Frontend Frameworks": ("framework", ["frontend framework", "front-end framework", "react", "angular", "vue"]),
    "System Design": ("architecture", ["system design", "high level design", "hld"]),
    "Distributed Systems": ("architecture", ["distributed systems"]),
    "Microservices": ("architecture", ["microservices"]),
    "Authentication": ("security", ["authentication"]),
    "JWT": ("security", ["jwt", "json web token"]),
    "OAuth": ("security", ["oauth", "oauth2", "oauth 2.0"]),
    "Authorization": ("security", ["authorization"]),
    "Web Security": ("security", ["web security", "application security", "secure coding", "appsec", "api security"]),
    "OWASP": ("security", ["owasp"]),
    "OOP": ("concepts", ["oop", "oops", "object oriented", "object-oriented", "object oriented programming",
                         "object-oriented programming", "encapsulation", "inheritance", "polymorphism", "classes"]),
    "Operating Systems": ("concepts", ["operating systems", "operating system", "os concepts"]),
    "Machine Learning": ("ml", ["machine learning"]),
    "Deep Learning": ("ml", ["deep learning"]),
    "TensorFlow": ("ml_framework", ["tensorflow"]),
    "PyTorch": ("ml_framework", ["pytorch"]),
    "scikit-learn": ("ml_library", ["scikit-learn", "sklearn"]),
    "Pandas": ("data", ["pandas"]),
    "NumPy": ("data", ["numpy"]),
    "Statistics": ("data", ["statistics", "statistical analysis"]),
    "Probability": ("data", ["probability"]),
    "Testing": ("devops", ["unit testing", "unit tests", "test automation"]),
    "Jest": ("devops", ["jest"]),
    "Pytest": ("devops", ["pytest"]),
    "JUnit": ("devops", ["junit"]),
    "Agile": ("process", ["agile", "scrum", "sprint planning", "kanban"]),
    "SDLC": ("process", ["sdlc", "software development life cycle", "software development lifecycle"]),
    "Communication": ("soft_skill", ["communication", "communicate", "presentation skills", "verbal communication"]),
    "Teamwork": ("soft_skill", ["teamwork", "team work", "collaboration", "cross-functional"]),
    "Problem Solving": ("soft_skill", ["problem solving", "problem-solving", "leetcode"]),
    "Debugging": ("soft_skill", ["debugging"]),
    "Troubleshooting": ("soft_skill", ["troubleshooting"]),
    "UI/UX": ("design", ["ui/ux", "user experience and interface"]),
    "User Interface Design": ("design", ["user interface", "ui design"]),
    "User Experience Design": ("design", ["user experience", "ux design", "usability"]),
    "Open Source": ("experience", ["open source", "open-source", "open-source contribution"]),
    "Hackathons": ("experience", ["hackathon", "hackathons", "coding competition", "programming contest"]),
    "Cloud Computing": ("cloud", ["cloud computing", "cloud platform", "cloud platforms", "aws", "azure", "gcp"]),
    "NoSQL": ("database", ["nosql", "non-relational database", "non relational database", "mongodb", "cassandra",
                           "redis", "dynamodb"]),
    "Web Development": ("framework", ["web development", "javascript", "html", "css", "react", "angular",
                                      "vue", "node.js"]),
    "Programming Fundamentals": ("programming", ["programming fundamentals", "programming concepts", "programming",
                                                  "python", "java", "javascript", "c++", "c#", "go", "rust"]),
    "Internship Experience": ("experience", ["internship", "internship experience", "intern"]),
    "Model Evaluation": ("ml", ["model evaluation", "model validation", "evaluation metrics"]),
    "Networking": ("concepts", ["networking", "computer networks", "network protocols"]),
}


def category_of(skill: str) -> str:
    return TAXONOMY.get(skill, ("other", []))[0]


def find_skills(text: str) -> dict[str, int]:
    """Return canonical skill mentions using bounded, case-insensitive aliases."""
    found: dict[str, int] = {}
    source = text or ""
    for name, (_, aliases) in TAXONOMY.items():
        # Longer aliases first; escaped aliases avoid accidental regex syntax.
        alternatives = "|".join(
            (r"(?<![\w.])" + re.escape(alias) + r"(?![\w])")
            if alias.lower() == "js"
            else r"(?<![\w])" + re.escape(alias) + r"(?![\w])"
            for alias in sorted(aliases, key=len, reverse=True)
        )
        if not alternatives:
            continue
        n = len(re.findall(rf"(?:{alternatives})", source, re.I))
        if n:
            found[name] = n
    return found


def canonical_requirement(skill: str) -> str:
    """Normalize free-form LLM/JD requirement labels to stable taxonomy keys."""
    raw = re.sub(r"[^a-z0-9+#/ ]", " ", (skill or "").lower())
    raw = re.sub(r"\s+", " ", raw).strip()
    aliases = {
        "Programming Fundamentals": ("programming", "programming language", "programming concepts", "fundamental knowledge of programming"),
        "DSA": ("data structures and algorithms",),
        "Git": ("git",),
        "Version Control": ("version control", "source control", "git/github", "git and github"),
        "Communication": ("communication", "effective communication"),
        "Teamwork": ("teamwork", "team work", "collaboration"),
        "Problem Solving": ("debugging", "problem solving", "problem-solving"),
        "SDLC": ("sdlc", "software development lifecycle", "software development life cycle"),
        "Testing": ("unit testing", "test driven development", "test-driven development", "tdd"),
        "Agile": ("agile", "scrum"),
        "CI/CD": ("ci/cd", "continuous integration", "continuous deployment"),
        "NoSQL": ("nosql", "non relational database", "non-relational database"),
        "Web Development": ("web development",),
        "Backend Development": ("backend development", "back end development", "server side development"),
        "Database Knowledge": ("database knowledge", "database systems"),
        "Personal Projects": ("personal coding projects", "personal projects", "coding project"),
        "Open Source": ("open source", "open-source"),
        "Hackathons": ("hackathon", "coding competition", "programming competition"),
        "Cloud Computing": ("cloud computing", "cloud platform", "cloud platforms"),
        "Docker": ("docker",),
        "UI/UX": ("ui/ux", "ui ux", "user experience", "user interface"),
        "Computer Science Education": ("computer science", "computer science degree", "related degree", "enrolled in a computer science"),
        "Internship Experience": ("internship", "internship experience", "co-op", "coop"),
        "Frontend Frameworks": ("frontend framework", "front-end framework", "frontend frameworks"),
    }
    if re.search(r"(?<![\w])(?:version control|source control)(?![\w])", raw):
        return "Version Control"

    # Prefer named technologies in longer job requirement labels before broad
    # concepts such as "programming" can capture a more specific skill.
    generic = {
        "Programming Fundamentals", "Version Control", "Cloud Computing",
        "Web Development", "Backend Development", "Database Knowledge",
    }
    exact = []
    for canonical, (_, terms) in TAXONOMY.items():
        if canonical in generic:
            continue
        canonical_label = re.sub(r"[^a-z0-9+#/ ]", " ", canonical.lower()).strip()
        term_labels = {
            re.sub(r"[^a-z0-9+#/ ]", " ", term.lower()).strip()
            for term in terms
        }
        if raw == canonical_label or raw in term_labels:
            return canonical
        for term in terms:
            normalized_term = re.sub(r"[^a-z0-9+#/ ]", " ", term.lower()).strip()
            if normalized_term and re.search(
                rf"(?<![\w]){re.escape(normalized_term)}(?![\w])", raw
            ):
                exact.append((len(normalized_term), canonical))
    if exact:
        return max(exact)[1]
    for canonical, phrases in aliases.items():
        if any(re.search(rf"(?<![\w]){re.escape(p)}(?![\w])", raw) for p in phrases):
            return canonical
    for canonical, (_, terms) in TAXONOMY.items():
        canonical_label = re.sub(r"[^a-z0-9+#/ ]", " ", canonical.lower()).strip()
        term_labels = {
            re.sub(r"[^a-z0-9+#/ ]", " ", term.lower()).strip()
            for term in terms
        }
        if raw == canonical_label or raw in term_labels:
            return canonical
    return (skill or "").strip()
