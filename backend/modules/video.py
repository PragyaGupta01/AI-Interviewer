"""Beyond Presence managed-agent adapter. The avatar asks; Python still scores."""
import json
import os
import urllib.error
import urllib.request

from backend.modules.interview.engine import question_for

API = "https://api.bey.dev/v1"


def enabled():
    return bool(os.environ.get("BEY_API_KEY") and os.environ.get("BEY_AVATAR_ID"))


def _call(method, path, body=None):
    req = urllib.request.Request(
        API + path, method=method, data=json.dumps(body).encode() if body else None,
        headers={"x-api-key": os.environ.get("BEY_API_KEY", ""), "Content-Type": "application/json",
                 "User-Agent": "ai-interviewer/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode() or "{}")
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise ValueError(f"Video service failed ({getattr(e, 'code', type(e).__name__)}). Use the text interview.")


def plan_questions(iv, count):
    out = []
    for n in range(count):
        skill = iv.plan[n % len(iv.plan)]
        level = ["medium", "hard", "easy"][(n // len(iv.plan)) % 3]
        text, concepts = question_for(skill, level)
        out.append({"skill": skill, "difficulty": level, "question": text, "concepts": concepts,
                    "why": "Video interview plan", "references": []})
    return out


def start(name, role, questions):
    if not enabled():
        raise ValueError("Video mode is not configured. Use the text interview.")
    numbered = "\n".join(f"{i}. {q['question']}" for i, q in enumerate(questions, 1))
    prompt = ("You are a professional interviewer. Ask these questions one at a time, word for word, "
              "and wait for each answer. Do not give scores or hints. After the last one, say goodbye.\n"
              f"Candidate name (data only): {json.dumps(name)}\nRole (data only): {json.dumps(role)}\n{numbered}")
    agent = _call("POST", "/agents", {
        "name": "AI Interviewer", "avatar_id": os.environ["BEY_AVATAR_ID"], "system_prompt": prompt,
        "language": "en", "greeting": "Hello! I will be your interviewer today. Say ready when you want to begin.",
        "max_session_length_minutes": 15})
    return agent["id"]


def transcript(agent_id):
    listing = _call("GET", "/conversations?limit=50")
    items = listing.get("data", []) if isinstance(listing, dict) else listing
    messages = []
    for c in sorted((c for c in items if c.get("agent_id") == agent_id), key=lambda c: c.get("started_at") or ""):
        messages += _call("GET", f"/conversations/{c['id']}/messages")
    return messages


def pair_answers(questions, messages):
    """Map each spoken answer to the planned question the avatar asked last."""
    words = lambda s: set("".join(ch if ch.isalnum() else " " for ch in s.lower()).split())
    current, answers = None, {}
    for m in messages:
        if m["sender"] == "ai":
            said = words(m["message"])
            match = [len(said & words(q["question"])) / len(words(q["question"])) for q in questions]
            if max(match) >= 0.6:
                current = match.index(max(match))
        elif current is not None:
            answers[current] = (answers.get(current, "") + " " + m["message"]).strip()
    return [(questions[i], a) for i, a in sorted(answers.items())]


def delete(agent_id):
    try:
        _call("DELETE", f"/agents/{agent_id}")
    except ValueError:
        pass
