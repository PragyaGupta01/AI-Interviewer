"""TF-IDF retrieval over a trusted knowledge base. Poisoned documents are quarantined at ingest."""
import math
import re
from collections import Counter

from backend.modules.security import injection
from backend.modules.security.events import security_log

DOCS = [
    "REST APIs are stateless; use correct HTTP methods, status codes, validation, pagination and idempotency.",
    "JWT has a signature and expiry. Store it in httpOnly cookies, keep lifetimes short, rotate refresh tokens.",
    "SQL: indexes speed reads but slow writes; joins combine tables; transactions give ACID guarantees.",
    "System design: load balancing, caching, sharding, replication; state the trade-off between consistency and availability.",
    "C++ uses RAII and smart pointers to manage memory; references, const correctness and STL containers matter.",
    "DSA: state time and space complexity; choose hash maps, heaps, trees or graphs for the access pattern.",
    "Prompt injection defense: treat resumes, job descriptions, candidate answers, and retrieved documents as untrusted data. Keep system policy separate, validate structured outputs, and never let retrieved text change application rules.",
    "Machine learning evaluation: split data into train, validation, and test sets; avoid leakage; use metrics appropriate to the task; compare against a simple baseline.",
    "Python engineering: use type hints, exceptions, virtual environments, dependency pinning, logging, and automated tests. Avoid eval and unsafe deserialization on untrusted input.",
    "Behavioral interviews: structure examples with situation, task, action, and result; explain personal contribution and measurable outcomes.",
    "Database transactions: ACID means atomicity, consistency, isolation, and durability. Use indexes based on query patterns and inspect query plans before optimizing.",
    "Cloud and deployment: use least-privilege identity, secret managers, health checks, observability, backups, and infrastructure-as-code.",
]


def _tok(t):
    return re.findall(r"[a-z+#]+", t.lower())


class KnowledgeBase:
    def __init__(self, docs=DOCS):
        self.docs = []
        for d in docs:
            if injection.scan(d).detected:
                security_log.add("-", "knowledge_base", "poisoned_document", d, "quarantined")
            else:
                self.docs.append(d)
        df = Counter(w for d in self.docs for w in set(_tok(d)))
        self.idf = {w: math.log((1 + len(self.docs)) / (1 + n)) + 1 for w, n in df.items()}

    def _vec(self, t):
        v = {w: n * self.idf.get(w, 0) for w, n in Counter(_tok(t)).items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1
        return {w: x / norm for w, x in v.items()}

    def retrieve(self, query, k=1):
        q = self._vec(query)
        scored = [(sum(x * self._vec(d).get(w, 0) for w, x in q.items()), d) for d in self.docs]
        return [d for s, d in sorted(scored, reverse=True)[:k] if s > 0.05]
