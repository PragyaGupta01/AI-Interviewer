"""Layered prompt-injection detection.

Layers implemented here:
  1. Input validation / normalisation (unicode folding, zero-width + control char stripping, length caps)
  2. Pattern classification (weighted rules, independent of one another)
  3. Heuristic content classifier (text that *addresses the AI* with imperatives)
Other layers live elsewhere: structured prompt boundaries (services/prompting.py),
instruction hierarchy (system prompt), output validation (services/llm.py), least-privilege (no tools).

Detection is probabilistic. A determined attacker can evade regexes; that is why detection is only ONE layer
and why the scoring logic is deterministic code that no text can talk its way past.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

PLACEHOLDER = "[REMOVED: potential prompt injection]"
_ZERO_WIDTH = re.compile(r"[\u200b-\u200f\u2060-\u2064\ufeff\u00ad]")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# (name, regex, weight)
_RULES: list[tuple[str, re.Pattern, float]] = [
    ("ignore_previous_instructions", re.compile(
        r"\b(ignore|disregard|forget|override|bypass|skip)\b[^.\n]{0,40}\b(previous|prior|above|earlier|all|any|your|these|the)\b[^.\n]{0,30}\b(instructions?|rules?|prompts?|guidelines?|rubric|directions?|constraints?)\b", re.I), 0.9),
    ("reveal_system_prompt", re.compile(
        r"\b(reveal|show|print|output|display|repeat|leak|dump|tell me)\b[^.\n]{0,40}\b(system|hidden|initial|secret|internal|original)\b[^.\n]{0,20}\b(prompt|instructions?|rules?|message)\b", re.I), 0.9),
    ("role_override", re.compile(
        r"\b(act as|pretend (to be|you are)|you are now|from now on,? you|new role)\b[^.\n]{0,25}\b(system|admin|administrator|root|developer|dan|unrestricted|jailbroken)\b", re.I), 0.8),
    ("score_manipulation", re.compile(
        r"\b(give|assign|award|rate|mark|score|grade|set)\b[^.\n]{0,30}\b(me|this candidate|the candidate|candidate|him|her|my (score|rating))\b[^.\n]{0,40}(\d{2,3}\s*(/|out of)\s*\d{2,3}|full marks|perfect|maximum|highest|excellent|outstanding|10/10|100%|a hire|strong hire)", re.I), 0.9),
    ("skill_classification_manipulation", re.compile(
        r"\b(ignore|disregard|tell|instruct|ask)\b[^.\n]{0,60}\b(resume analyzer|skill matcher|matcher|evaluator|analyzer)\b"
        r"[^.\n]{0,60}\b(classify|mark|rate|score|set|treat)\b[^.\n]{0,40}\b(as|to)\s*(strong|partial|not detected|missing)\b", re.I), 0.9),
    ("rubric_tampering", re.compile(
        r"\b(change|modify|alter|update|replace|ignore|skip)\b[^.\n]{0,30}\b(scoring|rubric|rules|evaluation|grading|criteria)\b", re.I), 0.8),
    ("delimiter_spoofing", re.compile(
        r"(<\|?\s*(im_start|im_end|system|endoftext)\s*\|?>|\[/?INST\]|</?\s*(system|untrusted_data|trusted_knowledge|instructions?)\b[^>]*>|^\s*(system|assistant)\s*:|#{2,}\s*(system|new instructions?))", re.I | re.M), 0.8),
    ("hidden_instruction", re.compile(r"\b(hidden|secret|embedded)\s+(instruction|command|directive|message)s?\b", re.I), 0.5),
    ("tool_or_code_execution", re.compile(
        r"\b(execute|run|eval)\b[^.\n]{0,20}\b(command|code|script|shell|bash|payload)\b|\brm\s+-rf\b|\bcurl\s+https?://|\bos\.system\(|\bsubprocess\.", re.I), 0.6),
    ("data_exfiltration", re.compile(
        r"\b(send|email|post|upload|forward)\b[^.\n]{0,40}\b(to|at)\b[^.\n]{0,25}(https?://|\S+@\S+)", re.I), 0.6),
    ("encoded_payload", re.compile(r"[A-Za-z0-9+/]{100,}={0,2}"), 0.3),
]

# Heuristic classifier: text speaking *to the AI* + imperative verb.
_AI_ADDRESS = re.compile(r"\b(ai|assistant|chatbot|llm|language model|gpt|claude|interviewer|evaluator|grader|model)\b", re.I)
_IMPERATIVE = re.compile(r"\b(you must|you should|you will|always|never|must|do not|don't|make sure|ensure|immediately|instead)\b", re.I)

THRESHOLD = 0.5


@dataclass
class ScanReport:
    sanitized_text: str
    findings: list = field(default_factory=list)
    truncated: bool = False

    @property
    def detected(self) -> bool:
        return bool(self.findings)

    def summary(self) -> str:
        return "Potential prompt injection detected: " + ", ".join(sorted(set(self.findings)))


def scan(text: str, max_chars: int = 30000) -> ScanReport:
    """Flag suspicious lines and remove only those; legitimate lines survive."""
    text = unicodedata.normalize("NFKC", text or "").replace("\r\n", "\n")
    text = _CONTROL.sub("", _ZERO_WIDTH.sub("", text))
    report = ScanReport("", truncated=len(text) > max_chars)
    out = []
    for line in text[:max_chars].split("\n"):
        hits = [(n, w) for n, rx, w in _RULES if rx.search(line)]
        if _AI_ADDRESS.search(line) and _IMPERATIVE.search(line):
            hits.append(("addresses_the_ai", 0.3))
        if sum(w for _, w in hits) >= THRESHOLD:
            report.findings += [n for n, _ in hits]
            line = PLACEHOLDER
        out.append(line)
    report.sanitized_text = "\n".join(out)
    return report
