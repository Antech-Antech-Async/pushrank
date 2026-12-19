"""Optional OpenRouter / OpenAI-compatible BYOK drafter for standalone CLI (`pushrank tailor`).

NOT required when using PushRank via MCP / AI Agents (the user's agent acts as the LLM).
Guarantees:
  - Explicit consent before any outbound network request.
  - Contact PII (`identity`) is NEVER sent to external LLM providers.
  - API keys stored outside repo at `~/.config/pushrank/byok.env` (0600), never logged.
  - Every LLM-proposed ResumeSpec MUST pass `audit_resume_spec` before rendering.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

from pushrank.schema import Profile, ResumeSpec, parse_resume_spec
from pushrank.vault import sanitize_profile_for_llm

DEFAULT_BYOK_ENV_FILE = Path.home() / ".config" / "pushrank" / "byok.env"
OPENROUTER_ENDPOINT = "https://openrouter.ai/api/v1"
OPENROUTER_DEFAULT_MODEL = "nvidia/nemotron-3-ultra-550b-a55b:free"
OLLAMA_ENDPOINT = "http://127.0.0.1:11434/v1"
OLLAMA_DEFAULT_MODEL = "qwen2.5:7b"

TransportFn = Callable[[str, dict[str, str], dict[str, Any], float], dict[str, Any]]


@dataclass(frozen=True)
class ByokConfig:
    provider: str
    endpoint_url: str
    model: str
    api_key: str = ""
    timeout_seconds: float = 60.0
    is_local: bool = False


def normalize_endpoint(url: str) -> str:
    cleaned = (url or "").strip().rstrip("/")
    if not cleaned:
        raise ValueError("BYOK endpoint URL must not be empty.")
    if cleaned.endswith("/v1") or cleaned.endswith("/openai"):
        return f"{cleaned}/chat/completions"
    return cleaned


def write_byok_env(
    path: Path,
    *,
    provider: str,
    endpoint_url: str,
    model: str,
    api_key: str = "",
    timeout_seconds: float = 60.0,
) -> Path:
    resolved = path.expanduser()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# PushRank local CLI BYOK config (keep outside git repositories)",
        f"PUSHRANK_BYOK_PROVIDER={provider.strip()}",
        f"PUSHRANK_BYOK_ENDPOINT={endpoint_url.strip()}",
        f"PUSHRANK_BYOK_MODEL={model.strip()}",
        f"PUSHRANK_BYOK_API_KEY={api_key.strip()}",
        f"PUSHRANK_BYOK_TIMEOUT={timeout_seconds}",
    ]
    tmp = resolved.with_suffix(resolved.suffix + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(resolved)
    os.chmod(resolved, 0o600)
    return resolved


def load_byok_env(path: Path) -> dict[str, str]:
    vals: dict[str, str] = {}
    if not path.is_file():
        return vals
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in {"'", '"'}:
            v = v[1:-1]
        if k:
            vals[k] = v
    return vals


def build_byok_config(
    *,
    env: Mapping[str, str] | None = None,
    env_file: Path | None = None,
    model_override: str | None = None,
) -> ByokConfig:
    merged: dict[str, str] = {}
    target = env_file or DEFAULT_BYOK_ENV_FILE
    if target.is_file():
        merged.update(load_byok_env(target))
    merged.update(dict(os.environ if env is None else env))

    provider = (merged.get("PUSHRANK_BYOK_PROVIDER") or "openrouter").strip()
    raw_ep = (merged.get("PUSHRANK_BYOK_ENDPOINT") or "").strip()
    model = (model_override or merged.get("PUSHRANK_BYOK_MODEL") or "").strip()
    api_key = (merged.get("PUSHRANK_BYOK_API_KEY") or "").strip()
    if not raw_ep or not model:
        raise ValueError(
            "CLI BYOK is not configured. Run `pushrank setup-byok` (or use PushRank via MCP in your AI agent without any API key)."
        )
    ep = normalize_endpoint(raw_ep)
    is_local = "127.0.0.1" in ep.lower() or "localhost" in ep.lower()
    timeout = float(merged.get("PUSHRANK_BYOK_TIMEOUT") or "60")
    return ByokConfig(
        provider=provider,
        endpoint_url=ep,
        model=model,
        api_key=api_key,
        timeout_seconds=timeout,
        is_local=is_local,
    )


def _http_post(
    endpoint_url: str,
    headers: dict[str, str],
    body: dict[str, Any],
    timeout_seconds: float,
) -> dict[str, Any]:
    req = urllib.request.Request(
        endpoint_url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _extract_json(raw: str) -> dict[str, Any]:
    cleaned = (raw or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, dict):
            return obj
    except json.JSONDecodeError:
        pass
    s, e = cleaned.find("{"), cleaned.rfind("}")
    if s != -1 and e > s:
        obj = json.loads(cleaned[s : e + 1])
        if isinstance(obj, dict):
            return obj
    raise ValueError("BYOK provider did not return a valid JSON ResumeSpec object.")


def propose_resume_spec_via_byok(
    profile: Profile,
    jd_text: str,
    gap_report: dict[str, Any],
    *,
    config: ByokConfig,
    template: str = "general",
    paper_size: str = "letter",
    target_pages: int = 2,
    target_role: str = "",
    target_company: str = "",
    transport: TransportFn = _http_post,
) -> tuple[ResumeSpec, dict[str, Any]]:
    """Ask a user-configured BYOK model to produce a strictly grounded ResumeSpec JSON."""
    sanitized = sanitize_profile_for_llm(profile)
    payload = {
        "target_role": target_role or "Target Role",
        "target_company": target_company,
        "template": template,
        "paper_size": paper_size,
        "target_pages": target_pages,
        "job_description": jd_text,
        "gap_analysis": gap_report,
        "profile": sanitized,
    }

    system_prompt = (
        "You are PushRank's Resume Spec Drafter. Return ONLY valid JSON matching ResumeSpec:\n"
        '{"target_role": "...", "target_company": "...", "template": "...", "paper_size": "...", '
        '"target_pages": 1, "summary": "2-3 concrete sentences", '
        '"skills": {"Category": ["Skill1"]}, '
        '"experience": [{"entry_id": "exp-1", "bullets": [{"text": "...", "evidence_ids": ["exp-1-ev-1"]}]}], '
        '"leadership": [{"entry_id": "lead-1", "bullets": [{"text": "...", "evidence_ids": ["lead-1-ev-1"]}]}], '
        '"projects": [{"entry_id": "proj-1", "bullets": [{"text": "...", "evidence_ids": ["proj-1-ev-1"]}]}], '
        '"education_ids": ["edu-1"], "honor_ids": ["honor-1"], "credential_ids": ["cred-1"], '
        '"include_languages": true}\n'
        "STRICT RULES:\n"
        "1. Every bullet MUST cite real confirmed evidence_ids from profile.\n"
        "2. NEVER invent metrics, numbers, tools, or technologies absent from the cited evidence.\n"
        "3. NEVER escalate supportive roles (membantu/assisted/intern) into led/managed/orchestrated.\n"
        "4. NEVER turn platform scope (served X users) into personal growth (grew users to X).\n"
        "5. NEVER claim commercial/production launch for concept or prototype projects.\n"
        "6. Respect all caution notes and omit items in preferences.excluded.\n"
        "7. Write clean, grammar-accurate bullets in profile.preferences.cv_language."
    )

    headers: dict[str, str] = {"Content-Type": "application/json"}
    if config.api_key:
        headers["Authorization"] = f"Bearer {config.api_key}"
    if "openrouter.ai" in config.endpoint_url.lower():
        headers["HTTP-Referer"] = "https://github.com/Antech-Antech-Async/pushrank"
        headers["X-Title"] = "PushRank"

    body = {
        "model": config.model,
        "temperature": 0.15,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
    }

    try:
        resp = transport(config.endpoint_url, headers, body, config.timeout_seconds)
    except urllib.error.HTTPError as exc:
        snippet = exc.read().decode("utf-8", errors="replace")[:300]
        msg = f"HTTP {exc.code}: {exc.reason} | {snippet}".replace(config.api_key or "\0", "[REDACTED]")
        raise RuntimeError(msg) from exc
    except Exception as exc:
        msg = str(exc).replace(config.api_key or "\0", "[REDACTED]")
        raise RuntimeError(msg) from exc

    content = ""
    if isinstance(resp.get("choices"), list) and resp["choices"]:
        content = str((resp["choices"][0].get("message") or {}).get("content") or "")
    elif "experience" in resp or "target_role" in resp:
        content = json.dumps(resp)

    spec_dict = _extract_json(content)
    spec_dict.setdefault("target_role", target_role or "Target Role")
    spec_dict.setdefault("target_company", target_company)
    spec_dict["template"] = template
    spec_dict["paper_size"] = paper_size
    spec_dict["target_pages"] = target_pages
    spec = parse_resume_spec(spec_dict)

    meta = {
        "provider": config.provider,
        "model": resp.get("model") or config.model,
        "usage": resp.get("usage"),
    }
    return spec, meta
