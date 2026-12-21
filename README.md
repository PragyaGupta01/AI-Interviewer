# AI Interviewer

A resume-aware mock interview prototype with a deterministic control plane and optional LLM reasoning layer.

## Quick start

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Add LLM_API_KEY and choose LLM_PROVIDER in .env (optional)
python -m backend.app
```

Open http://127.0.0.1:8000. Create an account or choose demo access. Without an LLM API key, the application runs in deterministic fallback mode.

## User flow

1. Create an account, sign in, or continue with isolated demo access. Demo credentials are `demo@aiinterviewer.com` / `Demo@123`; the login page also offers one-click demo access.
2. Upload or paste a resume.
3. Enter a target job title. A job description is optional.
4. Review generalized role requirements and resume evidence match.
5. Start a text or configured video interview.
6. Answer questions and review a skill report and learning roadmap.

A title-only profile is a generalized estimate, not a claim about any particular employer. Supplying a job description produces a more specific profile.

## Architecture

```text
Resume + role/JD
       |
File validation -> PII redaction -> injection scan
       |                               |
Candidate profile                 Job intelligence
       |                      (LLM or deterministic templates)
       +---------------+---------------+
                       |
                  Skill matching
                       |
              Interview state machine
                       |
             LLM question generation
                       |
                 Candidate answer
                       |
             Injection scan + RAG
                       |
             LLM structured evaluator
                       |
          Pydantic validation + weighted score
                       |
          Application-controlled adaptation
                       |
              Report + learning roadmap
```

### LLM gateway

`backend/modules/llm/gateway.py` supports Anthropic Messages API and OpenAI-compatible chat-completions APIs (including providers such as Groq and local compatible servers). Configure `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, and optionally `LLM_BASE_URL`. API keys stay on the backend. Model responses are parsed as JSON and validated with Pydantic. Provider failures fall back to deterministic behavior.

### RAG

The baseline knowledge base uses local TF-IDF retrieval. `backend/modules/rag/store.py` adds a hybrid local document store with optional semantic embeddings through `sentence-transformers`. Install it separately with:

```bash
pip install sentence-transformers
```

The semantic model downloads model weights on first use. If unavailable, lexical retrieval remains available. Retrieved documents are untrusted evidence, not instructions. The included small knowledge base is a demonstration; add reviewed technical references before relying on it.

### Control plane and scoring

The application state machine controls question sequencing and difficulty changes. The six rubric dimensions remain weighted in deterministic Python code: correctness 0.30, depth 0.20, reasoning 0.15, relevance 0.10, completeness 0.15, practical 0.10. The LLM supplies validated dimension assessments; it cannot set the final weighted score or directly change application state.

## API endpoints

- `POST /api/analyze` — parse resume and generate the skill-gap preview without starting the interview.
- `POST /api/session` — restore the current account's active interview after a page refresh.
- `POST /api/begin` — begin the interview for an analyzed session.
- `POST /api/start` — backward-compatible analyze-and-start endpoint.
- `POST /api/answer` — submit an answer and advance the state machine.
- `POST /api/video/start` — start a video interview when the video service is configured.
- `POST /api/video/finish` — score the completed video interview transcript.
- `POST /api/delete` — delete the in-memory session and its security events.
- `POST /api/auth/signup` — create an account and sign in.
- `POST /api/auth/login` — sign in to an existing account.
- `POST /api/auth/demo` — create a temporary isolated demo session.
- `POST /api/auth/logout` — revoke the browser session and its active interview data.
- `GET /api/auth/session` — return the current account or demo identity.

## Tests

```bash
python -m unittest discover -s tests -v
```

## Important limitations

- Account records and hashed browser-session tokens are stored in `backend/data/accounts.sqlite3`; sessions last 24 hours by default or 30 days when “Remember me” is selected, and are refreshed while active. Passwords are stored as salted PBKDF2-HMAC-SHA256 hashes.
- The fixed demo account is public demonstration access, not production authentication. Its password is verified server-side against a salted hash; the browser JavaScript does not contain demo credentials.
- Interview state and rate limits remain in memory and disappear on restart. The active interview can be restored after a page refresh while the server process is still running; signing out deletes that account's active interview state.
- Account recovery, email verification, MFA, and cross-process rate limiting are not implemented.
- Role templates are intentionally generalized; a real employer JD is more accurate.
- The built-in knowledge corpus is small and illustrative, not a comprehensive technical reference library.
- Prompt-injection scanning is heuristic and cannot guarantee detection.
- Video interviews are available when the Beyond Presence service and avatar are configured; video mode uses a fixed question plan and is not adaptive in real time.
- This is not production-ready for public users or employment decisions. See [SECURITY.md](SECURITY.md).

## Added from the PRD
Flow: name → role → resume → analysis preview → text or video → scored report.

- Groq: set `LLM_PROVIDER=groq` and `GROQ_API_KEY` in `.env`.
- Video: set `BEY_API_KEY` and `BEY_AVATAR_ID`. A Beyond Presence managed agent asks a fixed question plan (its own LLM runs the conversation; it is not adaptive). Python then fetches the transcript and scores it with the same rubric (Groq if configured).


## Resume matching behavior

- Resume sections are parsed across common heading variants and inline headings. Technical skills are grouped by taxonomy category, while education, academic performance, experience, internships, projects, certifications, achievements and coursework remain separate.
- Skill aliases normalize direct synonyms (for example, JS to JavaScript, React.js to React, and RESTful APIs to REST APIs). Related technologies are not silently treated as equivalent (for example, MongoDB does not establish SQL proficiency).
- Each canonical skill has one normalized evidence record containing all source-tagged excerpts. Strength, detection, scoring, explanations, skill gaps and recommendations derive from that record rather than independently re-detecting evidence.
- Applied project, employment, internship and measurable achievement evidence can be strong; skills-list, coursework and certification evidence is partial. Generic summaries and education text do not prove technical skills, and education cannot establish open-source contributions.
- Each distinct requirement is counted once. Match scoring distributes 60% to must-have, 30% to preferred and 10% to nice-to-have skills, evenly within each populated tier. Strong, partial and not-detected evidence score 1.0, 0.6 and 0.0 respectively. The score is a resume-evidence match, not interview performance or a hiring prediction.
- The preview lists every priority gap, why it matters, and a suggested action. Missing means the parser found no supporting evidence, not that the candidate lacks the skill.
- A supplied job description takes precedence. Without one, the configured LLM provider generates a generalized role profile when available; the deterministic template is the fallback. Neither generalized profile represents verified employer requirements.
- Matching remains a heuristic; review parsed evidence and provide the actual employer job description for a more relevant assessment.

## Interview mode behavior and viva limitations

- **Text interview:** adaptive. The application chooses follow-up difficulty and the next skill using the score and its own state machine. The LLM may generate questions and assess answers when configured; application code calculates the weighted score and controls transitions.
- **Video interview:** not adaptive in real time. The application sends a pre-built fixed question plan to Beyond Presence. Beyond Presence's managed agent/LLM conducts the conversation. After the call, the app fetches the transcript and scores paired answers; Groq is used for scoring only when its API key is configured. Without an LLM key, deterministic fallback scoring is used.
- **Video dependency:** Beyond Presence API availability, avatar configuration, transcript shape, and free-plan usage/minutes must be tested in the provider dashboard before a demo. Provider quotas and plan terms can change.
- **Not implemented:** durable interview/report storage, PDF report export (the current report download is Markdown), live adaptive follow-up questions during video, and a larger reviewed RAG knowledge base.
- Interview sessions, event logs, and rate limits are process-local/in-memory and disappear on restart. This is a student prototype, not a production hiring system.
