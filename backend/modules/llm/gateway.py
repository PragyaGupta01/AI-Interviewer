"""Provider-independent JSON LLM gateway. No provider is required for local fallback mode."""
from __future__ import annotations
import json, os, urllib.request, urllib.error
from backend.config import settings
from backend.modules.llm.schemas import EvaluationOutput, GeneratedQuestion, RoleRequirements
from backend.modules.llm import prompts

class LLMUnavailable(RuntimeError):
    pass

class LLMGateway:
    def __init__(self):
        self.provider = settings.llm_provider.lower()
        self.api_key = settings.llm_api_key
        self.model = settings.llm_model
        self.base_url = settings.llm_base_url.rstrip("/")

    @property
    def enabled(self):
        return bool(self.api_key)

    def _request(self, system_prompt, user_prompt, max_tokens=None):
        if not self.enabled:
            raise LLMUnavailable("No LLM API key configured; deterministic mode is active.")
        if self.provider == "anthropic":
            url = self.base_url or "https://api.anthropic.com/v1/messages"
            payload = {"model": self.model, "max_tokens": max_tokens or settings.max_llm_tokens,
                       "system": system_prompt, "messages": [{"role":"user","content":user_prompt}]}
            headers = {"x-api-key": self.api_key, "anthropic-version":"2023-06-01"}
        else:  # OpenAI-compatible endpoints: OpenAI, Groq, local gateways, etc.
            url = (self.base_url or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
            payload = {"model": self.model, "temperature": 0.2,
                       "response_format":{"type":"json_object"},
                       "messages":[{"role":"system","content":system_prompt},{"role":"user","content":user_prompt}]}
            headers = {"Authorization":"Bearer "+self.api_key}
        data = json.dumps(payload).encode()
        req = urllib.request.Request(url, data=data, headers={"Content-Type":"application/json", "User-Agent":"ai-interviewer/1.0", **headers})
        try:
            with urllib.request.urlopen(req, timeout=settings.llm_timeout_s) as response:
                raw = json.loads(response.read().decode())
            if self.provider == "anthropic":
                content = "".join(x.get("text","") for x in raw.get("content",[]) if x.get("type")=="text")
            else:
                content = raw["choices"][0]["message"]["content"]
            # tolerate fenced JSON, but never execute model output
            content = content.strip()
            if content.startswith("```"):
                content = content.split("\n",1)[-1].rsplit("```",1)[0].strip()
            return json.loads(content)
        except urllib.error.HTTPError as exc:
            # HTTPError is also a file-like response; close it to avoid leaking
            # the response socket (including on 401/403 provider errors).
            exc.close()
            raise LLMUnavailable(f"LLM request failed: HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError, json.JSONDecodeError) as exc:
            raise LLMUnavailable(f"LLM request failed: {type(exc).__name__}") from exc

    def evaluate(self, context):
        raw = self._request("Return a valid assessment object. Follow the schema exactly.",
            prompts.EVALUATE.format(**context))
        return EvaluationOutput.model_validate(raw).model_dump()

    def question(self, context):
        raw = self._request("Return one valid interview question object.",
            prompts.QUESTION.format(**context), 450)
        return GeneratedQuestion.model_validate(raw).model_dump()

    def role_profile(self, role):
        raw = self._request("Return a generalized job-role profile as JSON.",
            prompts.ROLE.format(role=role), 650)
        return RoleRequirements.model_validate(raw).model_dump()

llm = LLMGateway()
