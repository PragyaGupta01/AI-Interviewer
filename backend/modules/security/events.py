"""Security event log (feeds the Security Dashboard). Bounded, in-memory; production: ship to SIEM."""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, asdict
from threading import Lock


@dataclass
class SecurityEvent:
    ts: float
    session_id: str
    source: str   # resume | job_description | candidate_answer | knowledge_base | upload | llm_output | api
    kind: str     # prompt_injection | validation_failure | blocked_request | poisoned_document | output_rejected | ...
    detail: str
    action: str   # sanitized | rejected | quarantined | blocked | logged

    def to_dict(self) -> dict:
        d = asdict(self)
        d["ts"] = round(self.ts, 2)
        return d


class SecurityLog:
    def __init__(self, maxlen: int = 2000):
        self._events: deque[SecurityEvent] = deque(maxlen=maxlen)
        self._lock = Lock()

    def add(self, session_id: str, source: str, kind: str, detail: str, action: str) -> SecurityEvent:
        ev = SecurityEvent(time.time(), session_id, source, kind, detail[:300], action)
        with self._lock:
            self._events.append(ev)
        return ev

    def for_session(self, session_id: str) -> list[dict]:
        with self._lock:
            return [e.to_dict() for e in self._events if e.session_id == session_id]

    def purge_session(self, session_id: str) -> None:
        with self._lock:
            self._events = deque((e for e in self._events if e.session_id != session_id), maxlen=self._events.maxlen)


security_log = SecurityLog()


def summarize(events: list[dict]) -> dict:
    by_kind: dict[str, int] = {}
    for e in events:
        by_kind[e["kind"]] = by_kind.get(e["kind"], 0) + 1
    return {
        "total": len(events),
        "prompt_injections": by_kind.get("prompt_injection", 0),
        "validation_failures": by_kind.get("validation_failure", 0),
        "blocked_requests": by_kind.get("blocked_request", 0) + by_kind.get("poisoned_document", 0) + by_kind.get("output_rejected", 0),
        "by_kind": by_kind,
    }