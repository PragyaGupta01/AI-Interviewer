"""Dashboard and JSON API on the standard library. Run: python -m backend.app"""
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import base64
import json
import secrets
import sqlite3
import ssl
import time
from collections import deque
from datetime import datetime
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from config import settings
from modules.interview.engine import Interview
from modules.job.analyzer import analyze_job
from modules.job.intelligence import analyze_role
from modules.resume.analyzer import analyze_resume
from modules.security.auth import (
    COOKIE_NAME,
    SESSION_TTL_SECONDS,
    AuthError,
    AuthStore,
)
from modules.security.events import security_log, summarize
from modules.security.files import extract_text
from modules.skills.gap import analyze_gap
from modules import video

SESSIONS, HITS, AUTH_HITS = {}, deque(), {}
PAGE = Path(__file__).with_name("index.html")
LANDING_PAGE = Path(__file__).with_name("landing.html")
LOGIN_PAGE = Path(__file__).with_name("login.html")
SIGNUP_PAGE = Path(__file__).with_name("signup.html")
AUTH_STYLES = Path(__file__).with_name("auth.css")
AUTH_SCRIPT = Path(__file__).with_name("auth.js")
AUTH = AuthStore()
INTERVIEW_API_PATHS = {
    "/api/start", "/api/analyze", "/api/session", "/api/begin", "/api/answer",
    "/api/delete", "/api/video/start", "/api/video/finish",
}
AUTH_POST_PATHS = {
    "/api/auth/signup", "/api/auth/login", "/api/auth/demo", "/api/auth/logout",
}


def view(sid):
    iv = SESSIONS[sid]["iv"]
    started = SESSIONS[sid].get("started", True)
    q = {k: v for k, v in iv.current.items() if k != "concepts"} if iv.current and started else None
    events = security_log.for_session(sid)
    s, report = SESSIONS[sid], iv.report()
    hist = report["questions"]
    report["dimensions"] = {k: round(sum(h["rubric"][k] for h in hist) / len(hist), 1)
                            for k in settings.rubric_weights} if hist else {}
    ranked = sorted(report["dimensions"], key=report["dimensions"].get, reverse=True)
    report["strengths"] = [k for k in ranked if report["dimensions"][k] >= 6]
    report["improvements"] = [k for k in ranked if report["dimensions"][k] < 6]
    total = len(s.get("video_plan", [])) if s.get("mode") == "video" else settings.question_count
    report["partial"] = s.get("mode") == "video" and len(hist) < total
    return {"session": sid, "question": q, "number": iv.asked, "report": report,
            "total": settings.question_count, "profile": s["profile"], "name": s["name"],
            "started": started,
            "role": iv.role, "mode": s.get("mode", "text"), "date": s["date"],
            "video_available": video.enabled(),
            "gap": iv.gap, "job_source": SESSIONS[sid].get("job_source", "provided job description"),
            "security": {**summarize(events), "events": events}}


def handle(path, body, auth_id=None):
    now = time.time()
    for sid in [s for s, v in SESSIONS.items() if now - v["ts"] > settings.session_ttl_seconds]:
        if SESSIONS[sid].get("agent"):
            video.delete(SESSIONS[sid]["agent"])
        del SESSIONS[sid]
        security_log.purge_session(sid)
    if path in ("/api/start", "/api/analyze"):
        name = str(body.get("name", "Candidate")).strip()[:80]
        if not name:
            raise ValueError("Enter your name.")
        sid = secrets.token_urlsafe(16)
        resume = (extract_text(body["filename"], base64.b64decode(body["data"])) if body.get("data")
                  else body.get("resume", ""))
        candidate = analyze_resume(resume, sid)
        if body.get("job", "").strip():
            job_profile = analyze_job(body["job"], sid)
            job_source = "user-provided job description"
        else:
            job_profile, job_source = analyze_role(body.get("role", ""), sid)
        gap = analyze_gap(candidate, job_profile)
        iv = Interview(gap, sid)
        iv.role = job_profile.title
        iv.resume_context = " ".join([p.title + ": " + p.description for p in candidate.projects])[:1800]
        profile = {
            "candidate": [candidate.name],
            "education": candidate.education[:5],
            "degree": [candidate.degree] if candidate.degree else [],
            "institution": [candidate.college] if candidate.college else [],
            "graduation year": [str(candidate.graduation_year)] if candidate.graduation_year else [],
            "academic performance": candidate.academic_performance[:5],
            "technical skills": [
                f"{group}: {', '.join(names)}" for group, names in candidate.skill_groups.items()
            ][:10],
            "experience": candidate.experience[:5],
            "internships": candidate.internships[:5],
            "projects": [
                f"{project.title}: {project.description}".strip(": ") for project in candidate.projects
            ][:6],
            "certifications": candidate.certifications[:5],
            "achievements": candidate.achievements[:5],
            "relevant coursework": candidate.coursework[:5],
        }
        SESSIONS[sid] = {"iv": iv, "ts": now, "job_source": job_source, "name": name, "profile": profile,
                         "date": datetime.now().strftime("%d %b %Y %H:%M"),
                         "started": path == "/api/start", "auth_id": auth_id}
        return view(sid)
    sid = body["session"]
    if sid not in SESSIONS:
        raise KeyError(sid)
    if auth_id is not None and SESSIONS[sid].get("auth_id") != auth_id:
        raise PermissionError("Interview session is unavailable.")
    if path == "/api/session":
        SESSIONS[sid]["ts"] = now
        return view(sid)
    if path == "/api/begin":
        SESSIONS[sid]["started"] = True
        SESSIONS[sid]["ts"] = now
        return view(sid)
    if path == "/api/video/start":
        s = SESSIONS[sid]
        if not s.get("agent"):
            s["video_plan"] = video.plan_questions(s["iv"], settings.question_count)
            s["agent"] = video.start(s["name"], s["iv"].role, s["video_plan"])
        s["ts"] = now
        return {"url": "https://bey.chat/" + s["agent"]}
    if path == "/api/video/finish":
        s = SESSIONS[sid]
        if not s.get("agent"):
            raise ValueError("No video interview is running.")
        pairs = video.pair_answers(s["video_plan"], video.transcript(s["agent"]))
        if not pairs:
            raise ValueError("No transcript yet. End the call, wait a moment and try again, or use text.")
        iv = s["iv"]
        iv.history.clear()
        for q, a in pairs:
            iv.score(q, a)
        iv.state, iv.current = "END", None
        s.update(mode="video", started=True, ts=now)
        video.delete(s.pop("agent"))
        return view(sid)
    if path == "/api/answer":
        SESSIONS[sid]["iv"].answer(str(body.get("answer", "")))
        SESSIONS[sid]["ts"] = now
        return view(sid)
    if path == "/api/delete":
        agent = SESSIONS.pop(sid, {}).get("agent")
        if agent:
            video.delete(agent)
        security_log.purge_session(sid)
        return {"deleted": True}
    raise KeyError(path)


def _purge_owned_sessions(auth_id):
    for sid, session in list(SESSIONS.items()):
        if session.get("auth_id") != auth_id:
            continue
        agent = session.get("agent")
        if agent:
            video.delete(agent)
        del SESSIONS[sid]
        security_log.purge_session(sid)


class Handler(BaseHTTPRequestHandler):
    def send(self, code, data, ctype="application/json", headers=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        if ctype.startswith("text/html"):
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-src https://bey.chat; base-uri 'none'; object-src 'none'; form-action 'self'; frame-ancestors 'none'")
        for name, value in headers or ():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def redirect(self, location):
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _session_token(self):
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return None
        morsel = cookie.get(COOKIE_NAME)
        return morsel.value if morsel else None

    def _session_cookie(self, token, max_age=SESSION_TTL_SECONDS):
        secure = isinstance(self.connection, ssl.SSLSocket) or (
            self.headers.get("X-Forwarded-Proto", "").split(",", 1)[0].strip().lower() == "https"
        )
        value = f"{COOKIE_NAME}={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}"
        if secure:
            value += "; Secure"
        return "Set-Cookie", value

    def _auth_limited(self):
        now = time.time()
        for address, hits in list(AUTH_HITS.items()):
            while hits and now - hits[0] > 60:
                hits.popleft()
            if not hits:
                del AUTH_HITS[address]
        address = self.client_address[0]
        hits = AUTH_HITS.setdefault(address, deque())
        if len(hits) >= 20:
            return True
        hits.append(now)
        return False

    def _json(self, code, value, headers=None):
        self.send(code, json.dumps(value).encode(), headers=headers)

    def do_GET(self):
        path = urlsplit(self.path).path
        try:
            if path == "/":
                return self.send(200, LANDING_PAGE.read_bytes(), "text/html; charset=utf-8")
            if path == "/login":
                if AUTH.resolve(self._session_token()):
                    return self.redirect("/dashboard")
                return self.send(200, LOGIN_PAGE.read_bytes(), "text/html; charset=utf-8")
            if path == "/signup":
                if AUTH.resolve(self._session_token()):
                    return self.redirect("/dashboard")
                return self.send(200, SIGNUP_PAGE.read_bytes(), "text/html; charset=utf-8")
            if path in ("/dashboard", "/index.html"):
                if not AUTH.resolve(self._session_token()):
                    return self.redirect("/login?next=%2Fdashboard")
                return self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if path == "/auth.css":
                return self.send(200, AUTH_STYLES.read_bytes(), "text/css; charset=utf-8")
            if path == "/auth.js":
                return self.send(200, AUTH_SCRIPT.read_bytes(), "text/javascript; charset=utf-8")
            if path == "/api/auth/session":
                token = self._session_token()
                identity = AUTH.resolve(token)
                if not identity:
                    return self._json(401, {"error": "Sign in to continue."})
                return self._json(200, {
                    "name": identity.name,
                    "email": identity.email,
                    "is_demo": identity.is_demo,
                }, [self._session_cookie(token, identity.session_ttl_seconds)])
            return self._json(404, {"error": "Not found."})
        except sqlite3.Error:
            return self._json(500, {"error": "Authentication storage is unavailable."})

    def do_POST(self):
        now = time.time()
        while HITS and now - HITS[0] > 60:
            HITS.popleft()
        HITS.append(now)
        try:
            raw_size = self.headers.get("Content-Length", "")
            if not raw_size.isdigit():
                return self.send(400, b'{"error":"Invalid request size."}')
            size = int(raw_size)
            if len(HITS) > settings.rate_limit_per_minute:
                return self.send(429, b'{"error":"Too many requests."}')
            content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if size <= 0 or size > settings.max_upload_bytes * 2 + 65536 or content_type != "application/json":
                return self.send(400, b'{"error":"Request refused."}')
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                return self.send(400, b'{"error":"JSON body must be an object."}')
            path = urlsplit(self.path).path
            token = self._session_token()
            if path in AUTH_POST_PATHS:
                if self._auth_limited():
                    return self._json(429, {"error": "Too many authentication attempts. Try again shortly."})
                if path == "/api/auth/signup":
                    identity, new_token = AUTH.register(
                        body.get("name"), body.get("email"), body.get("password")
                    )
                    return self._json(201, {
                        "redirect": "/dashboard",
                    }, [self._session_cookie(new_token, identity.session_ttl_seconds)])
                if path == "/api/auth/login":
                    identity, new_token = AUTH.login(
                        body.get("email"),
                        body.get("password"),
                        remember_me=body.get("remember_me") is True,
                    )
                    return self._json(200, {
                        "redirect": "/dashboard",
                    }, [self._session_cookie(new_token, identity.session_ttl_seconds)])
                if path == "/api/auth/demo":
                    identity, new_token = AUTH.create_demo()
                    return self._json(200, {
                        "redirect": "/dashboard",
                    }, [self._session_cookie(new_token, identity.session_ttl_seconds)])
                identity = AUTH.logout(token)
                if identity:
                    _purge_owned_sessions(identity.session_id)
                return self._json(200, {"logged_out": True}, [
                    self._session_cookie("", 0)
                ])
            if path in INTERVIEW_API_PATHS:
                identity = AUTH.resolve(token)
                if not identity:
                    return self._json(401, {"error": "Sign in to continue."})
                return self._json(
                    200,
                    handle(path, body, identity.session_id),
                    [self._session_cookie(token, identity.session_ttl_seconds)],
                )
            return self._json(404, {"error": "Unknown API endpoint."})
        except AuthError as e:
            self._json(e.status, {"error": str(e)})
        except PermissionError:
            self._json(403, {"error": "Interview session is unavailable."})
        except sqlite3.Error:
            self._json(500, {"error": "Authentication storage is unavailable."})
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError) as e:
            self._json(400, {"error": str(e)[:200] or "Invalid request."})
        except KeyError:
            self._json(404, {"error": "Unknown or expired session."})


if __name__ == "__main__":
    port = int(os.environ.get("PORT",8000))
    print(f"Open http://0.0.0:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
