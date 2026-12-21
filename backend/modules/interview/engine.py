"""Planner, adaptive engine, rubric evaluator, state machine and roadmap. All deterministic."""
import re

from backend.config import settings
from backend.modules.rag.rag import KnowledgeBase, DOCS
from backend.modules.rag.store import HybridKnowledgeStore
from backend.modules.security import injection
from backend.modules.security.events import security_log
from backend.modules.llm.gateway import llm, LLMUnavailable

KB = KnowledgeBase()
HYBRID_KB = HybridKnowledgeStore(DOCS)
# skill: (easy, medium, hard, expected concepts)
BANK = {
    "C++": ("What is the difference between a pointer and a reference?", "How do you manage memory safely in C++?",
            "When would move semantics change performance?", "reference pointer memory raii smart move"),
    "DSA": ("Compare an array and a linked list.", "How would you find duplicates in a large list?",
            "Design an LRU cache and justify its complexity.", "complexity time space hash list"),
    "REST APIs": ("What do GET, POST, PUT and DELETE mean?", "How would you design error handling in a REST API?",
                  "How do you make payment requests idempotent?", "method status stateless validation idempot"),
    "SQL": ("What is a primary key?", "When would you add an index?", "How do you diagnose a slow join?",
            "key index join transaction query"),
    "System Design": ("What does a load balancer do?", "How would you design a URL shortener?",
                      "How would you scale it to heavy write traffic?", "cache shard replica balanc consistency"),
    "Authentication": ("What is stored inside a JWT?", "Why choose JWT over server-side sessions?",
                       "How would you prevent token theft and replay?", "signature expir cookie refresh revoc"),
}
LEVELS = ["easy", "medium", "hard"]
TRANSITIONS = {"START": ["QUESTION"], "QUESTION": ["ANSWER"], "ANSWER": ["EVALUATION"],
               "EVALUATION": ["DECISION"], "DECISION": ["QUESTION", "END"], "END": []}


def question_for(skill, level):
    if skill in BANK:
        *qs, concepts = BANK[skill]
        return qs[LEVELS.index(level)], concepts.split()
    text = [f"What is {skill} and when do you use it?", f"Describe how you have used {skill}.",
            f"What trade-offs or failures have you seen with {skill}?"][LEVELS.index(level)]
    return text, ["example", "trade", "performance", "error", "test"]


def evaluate(answer, concepts):
    low = answer.lower()
    words = len(low.split())
    hit = [c for c in concepts if c in low]
    cover = min(1.0, len(hit) / 3)
    reason = min(1.0, len(re.findall(r"\b(because|so that|therefore|trade|instead|whereas)\b", low)) / 2)
    practical = min(1.0, len(re.findall(r"\b(i used|i built|my project|for example|in production)\b", low)))
    length = min(1.0, words / 60)
    dims = {"correctness": cover, "depth": (cover + length) / 2, "reasoning": reason,
            "relevance": 1.0 if hit else 0.2 if words > 5 else 0, "completeness": len(hit) / len(concepts),
            "practical": practical}
    dims = {k: round(10 * v, 1) for k, v in dims.items()}
    score = round(sum(dims[k] * w for k, w in settings.rubric_weights.items()), 1)
    comm = round(10 * (0.6 * length + 0.4 * reason), 1)
    return {"score": score, "communication": comm, "rubric": dims,
            "missing": [c for c in concepts if c not in hit]}


class Interview:
    def __init__(self, gap, sid="-"):
        self.sid, self.gap, self.state, self.history = sid, gap, "START", []
        order = {"missing": 1.0, "unverified": 0.9, "partial": 0.8, "strong": 0.6}
        self.plan = [i["skill"] for i in sorted(gap["items"], key=lambda i: -i["weight"] * order[i["status"]])]
        if not self.plan:
            raise ValueError("No recognised skills in the job description.")
        self.area, self.asked, self.current = 0, 0, None
        self._ask("medium", "initial")

    def _move(self, to):
        if to not in TRANSITIONS[self.state]:
            raise ValueError(f"Invalid transition {self.state} -> {to}")
        self.state = to

    def _ask(self, level, action):
        skill = self.plan[self.area]
        text, concepts = question_for(skill, level)
        item = next(i for i in self.gap["items"] if i["skill"] == skill)
        why = f"The job lists {skill} as {item['tier']}; resume evidence is {item['status']}. Step: {action}."
        query = f"{skill} {text}"
        references = KB.retrieve(query, k=3)
        references.extend(x["text"] for x in HYBRID_KB.retrieve(query, k=3)
                          if x["text"] not in references)
        if llm.enabled:
            try:
                generated = llm.question({
                    "skill": skill, "difficulty": level, "role": getattr(self, "role", "target role"),
                    "resume": getattr(self, "resume_context", "No resume excerpt supplied."),
                    "history": str(self.history[-3:])[:2500],
                    "reference": " ".join(references)[:2500] or "No reference material retrieved."
                })
                text = generated["question"]
                why = generated.get("reason") or why
            except (LLMUnavailable, ValueError, TypeError):
                pass  # deterministic question bank is the safe fallback
        self._move("QUESTION")
        self.current = {"skill": skill, "difficulty": level, "question": text, "why": why,
                        "concepts": concepts, "references": references}
        self.asked += 1

    def answer(self, raw):
        if self.state != "QUESTION":
            raise ValueError("No question is waiting for an answer.")
        self._move("ANSWER")
        self._move("EVALUATION")
        q = self.current
        ev = self.score(q, raw)
        self._move("DECISION")
        self._decide(q, ev)

    def score(self, q, raw):
        """Sanitize, assess and record one answer (used by text and video)."""
        rep = injection.scan(raw, settings.max_answer_chars)
        if rep.detected:
            security_log.add(self.sid, "candidate_answer", "prompt_injection", rep.summary(), "sanitized")
        safe_answer = rep.sanitized_text.replace(injection.PLACEHOLDER, "")
        ref = [x.get("text", x) if isinstance(x, dict) else x for x in q.get("references", [])]
        ev = evaluate(safe_answer, q["concepts"])
        if llm.enabled:
            try:
                judged = llm.evaluate({"question": q["question"], "skill": q["skill"],
                    "difficulty": q["difficulty"], "reference": "\n".join(ref)[:3500],
                    "answer": safe_answer[:settings.max_answer_chars]})
                dims = {k: judged[k] for k in settings.rubric_weights}
                score = round(sum(dims[k] * w for k, w in settings.rubric_weights.items()), 1)
                ev = {"score": score, "communication": round(10 * (0.6 * min(1,len(safe_answer.split())/60) +
                    0.4 * min(1,len(re.findall(r"\b(because|therefore|for example|however)\b",safe_answer,re.I))/2)),1),
                    "rubric": dims, "missing": judged["missing_concepts"],
                    "strengths": judged["strengths"], "feedback": judged["feedback"], "evaluation_source":"llm"}
            except (LLMUnavailable, ValueError, TypeError, KeyError):
                ev["evaluation_source"] = "deterministic_fallback"
        else:
            ev["evaluation_source"] = "deterministic_fallback"
        self.history.append({**q, **ev, "answer": safe_answer, "reference": ref})
        return ev

    def _decide(self, q, ev):
        here = sum(h["skill"] == q["skill"] for h in self.history)
        i = LEVELS.index(q["difficulty"])
        more = here < settings.max_questions_per_area
        if ev["score"] < settings.low_score and more and i > 0:
            nxt = ("easy", "diagnostic")
        elif ev["score"] >= settings.high_score and more and i < 2:
            nxt = (LEVELS[i + 1], "harder")
        elif settings.low_score <= ev["score"] < settings.high_score and here == 1:
            nxt = (q["difficulty"] if i == 2 else LEVELS[i + 1], "follow_up")
        else:
            self.area += 1
            nxt = ("medium", "next_area")
        if self.asked >= settings.question_count or self.area >= len(self.plan):
            self._move("END")
            self.current = None
        else:
            self._ask(*nxt)

    def report(self):
        by = {}
        for h in self.history:
            by.setdefault(h["skill"], []).append(h["score"])
        skills = {k: round(sum(v) / len(v), 1) for k, v in by.items()}
        n = len(self.history) or 1
        tech = round(10 * sum(h["score"] for h in self.history) / n)
        comm = round(10 * sum(h["communication"] for h in self.history) / n)
        w = settings.overall_weights
        weak = sorted((k for k in skills if skills[k] < settings.high_score), key=skills.get)
        weak += [s for s in self.gap["critical_missing"] if s not in skills]
        return {"technical": tech, "communication": comm, "skills": skills,
                "overall": round(w["interview"] * tech + w["resume_fit"] * self.gap["technical_fit"]
                                 + w["communication"] * comm),
                "roadmap": [{"week": i + 1, "topic": s,
                             "why": f"Interview average {skills[s]}/10" if s in skills else "Required, not on resume",
                             "practice": f"Study {s}, then build one small project that uses it."}
                            for i, s in enumerate(weak[:6])],
                "questions": self.history}
