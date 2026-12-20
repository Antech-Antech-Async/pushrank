"""Agent-native local MCP stdio server for PushRank (zero dependencies, JSON-RPC 2.0).

In MCP mode, the user's AI Agent (Claude Desktop, Cursor, T3 Code, Windsurf, Codex)
acts as the LLM brain (zero BYOK API key required!), while PushRank provides:
  1. `init_profile`     — create/bootstrap `~/.pushrank/profile.json` from pasted CV/bio (after confirmation)
  2. `get_profile`      — read local Master Profile Vault (~/.pushrank/profile.json)
  3. `analyze_job_gap`  — 3-tier JD mapping (direct | transferable | gap) + questions
  4. `save_evidence`    — persist newly user-confirmed facts/projects into the Vault
  5. `audit_draft`      — deterministic anti-overclaim gate + provenance table
  6. `build_resume`     — audit gate + Harvard/MIT/General LaTeX render + local PDF compile

Also exposes MCP Prompt `tailor_cv` so any MCP host automatically runs the confirmation
dialog workflow without manual prompting.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, TextIO

from pushrank import __version__
from pushrank.auditor import audit_resume_spec
from pushrank.latex import build_resume_artifacts, detect_pdf_compiler, list_templates
from pushrank.ledger import query_applications
from pushrank.matcher import analyze_job_gap
from pushrank.schema import SchemaError, parse_profile, parse_resume_spec, write_json_atomic
from pushrank.vault import add_confirmed_evidence, load_vault, resolve_profile_path

SERVER_NAME = "pushrank"
SUPPORTED_PROTOCOLS: tuple[str, ...] = ("2025-03-26", "2024-11-05")

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "init_profile",
        "description": (
            "Initialize the user's local Master Profile Vault (~/.pushrank/profile.json) "
            "directly from structured CV/bio data pasted in chat, ONLY AFTER user confirmation."
        ),
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "user_confirmed": {
                    "type": "boolean",
                    "description": "Must be true; confirms user approved saving this initial profile.",
                },
                "profile": {
                    "type": "object",
                    "description": "Master Profile v2 JSON (identity, experience, projects, education, skills, etc.).",
                },
                "overwrite": {
                    "type": "boolean",
                    "description": "Default false; set true only if user explicitly confirms replacing an existing vault.",
                },
            },
            "required": ["user_confirmed", "profile"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_profile",
        "description": (
            "Read the user's local Master Profile Vault (identity, experience, projects, "
            "leadership, education, skills, cautions, and preferences)."
        ),
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "include_contact_pii": {
                    "type": "boolean",
                    "description": "Default false; set true only if user explicitly asks to inspect contact fields.",
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "analyze_job_gap",
        "description": (
            "Parse a pasted job description and classify every requirement against the user's "
            "Master Profile Vault as direct, transferable, or gap, returning skippable "
            "clarification questions to show in a user confirmation dialog."
        ),
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "job_description": {"type": "string"},
                "max_questions": {"type": "integer", "minimum": 0, "maximum": 5},
            },
            "required": ["job_description"],
            "additionalProperties": False,
        },
    },
    {
        "name": "save_evidence",
        "description": (
            "Save a new verified work, leadership, or project fact into the user's local Master "
            "Profile Vault ONLY AFTER the user explicitly confirms it in the agent dialog."
        ),
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "user_confirmed": {
                    "type": "boolean",
                    "description": "Must be true; confirms the user explicitly approved saving this fact.",
                },
                "section": {"type": "string", "enum": ["experience", "leadership", "projects"]},
                "entry_id": {
                    "type": "string",
                    "description": "Existing entry ID (e.g. exp-1, proj-1) or omit to create a new entry.",
                },
                "text": {"type": "string", "description": "Factual evidence statement."},
                "organization": {"type": "string"},
                "role": {"type": "string"},
                "period": {"type": "string"},
                "project_name": {"type": "string"},
                "project_type": {"type": "string"},
                "project_status": {"type": "string", "enum": ["concept", "prototype", "production"]},
                "caution": {"type": "string", "description": "Optional boundary or scope caution."},
            },
            "required": ["user_confirmed", "section", "text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "audit_draft",
        "description": (
            "Run PushRank's deterministic anti-overclaim gate (Identity Lock, Metric Lock, "
            "Unlisted-Tool Guard, Role-Escalation, Scope-vs-Outcome, Exclusion Lock) on a "
            "proposed ResumeSpec JSON and return a side-by-side provenance table for human review."
        ),
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {
                    "type": "object",
                    "description": "Tailored ResumeSpec JSON referencing Master Profile entry_ids and evidence_ids.",
                }
            },
            "required": ["spec"],
            "additionalProperties": False,
        },
    },
    {
        "name": "build_resume",
        "description": (
            "Enforce the deterministic Audit Gate, render an ATS-safe LaTeX CV "
            "(general [default] | harvard | mit), compile PDF locally, render PNG page previews, "
            "and run automated whitespace/proportion + ATS QA. Always outputs to `~/.pushrank/output/<output_name>/` "
            "unless a custom safe `output_dir` is explicitly requested by the user."
        ),
        "annotations": {
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "spec": {"type": "object"},
                "output_name": {
                    "type": "string",
                    "description": "Slug/filename stem (e.g. kraft_heinz_project_engineer_general).",
                },
                "output_dir": {
                    "type": "string",
                    "description": "Optional user-requested directory under $HOME. Omit to use ~/.pushrank/output/<output_name>/.",
                },
                "custom_template_path": {
                    "type": "string",
                    "description": "Optional path to a user-provided custom .tex template file under $HOME.",
                },
                "compile_pdf": {"type": "boolean", "description": "Default true."},
            },
            "required": ["spec", "output_name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_applications",
        "description": (
            "Query the local PushRank Application Ledger (~/.pushrank/applications/ledger.json) "
            "to inspect past tailored CVs, exact claimed evidence_ids, spec hashes, and artifact paths "
            "for interview preparation."
        ),
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "company": {"type": "string", "description": "Optional case-insensitive company substring filter."},
                "role": {"type": "string", "description": "Optional case-insensitive role substring filter."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
            "additionalProperties": False,
        },
    },
]

PROMPT_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "tailor_cv",
        "description": (
            "Interactive PushRank workflow: analyze a pasted job description against the user's "
            "Master Profile Vault, ask confirmation questions for gaps, audit every claim, and "
            "build a Harvard/MIT LaTeX + PDF CV."
        ),
        "arguments": [
            {
                "name": "job_description",
                "description": "Raw pasted job description text.",
                "required": True,
            },
            {
                "name": "template",
                "description": "LaTeX template: general (default, clean 2-page sans-serif), harvard, or mit.",
                "required": False,
            },
        ],
    }
]


def _safe_output_stem(raw_name: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in {"-", "_"} else "_" for ch in (raw_name or "").strip())
    cleaned = cleaned.strip("_")
    if not cleaned:
        raise SchemaError("invalid_output_name", "output_name must contain alphanumeric characters.")
    return cleaned


def _resolve_safe_output_dir(raw_dir: str | None, default_dir: Path, stem: str) -> Path:
    if not raw_dir or not raw_dir.strip():
        return default_dir / stem
    resolved = Path(raw_dir).expanduser().resolve()
    home = Path.home().resolve()
    try:
        resolved.relative_to(home)
    except ValueError as exc:
        raise SchemaError(
            "unsafe_output_dir",
            f"output_dir '{resolved}' must reside inside the user's home directory.",
        ) from exc
    forbidden = {home / ".ssh", home / ".config", home / ".gnupg"}
    for fb in forbidden:
        if resolved == fb or fb in resolved.parents:
            raise SchemaError("unsafe_output_dir", f"Writing to '{resolved}' is forbidden.")
    return resolved


class PushRankMcpServer:
    """Stateless-process MCP stdio server bound to one local Profile Vault and output directory."""

    def __init__(
        self,
        *,
        profile_path: Path | None = None,
        output_dir: Path | None = None,
        ledger_path: Path | None = None,
    ):
        self.profile_path = resolve_profile_path(profile_path)
        self.output_dir = (output_dir or (Path.home() / ".pushrank" / "output")).expanduser().resolve()
        self.ledger_path = (
            ledger_path.expanduser().resolve()
            if ledger_path
            else (self.output_dir.parent / "applications" / "ledger.json")
        )

    def _call_tool(self, name: str, arguments: Any) -> tuple[bool, dict[str, Any]]:
        if not isinstance(arguments, dict):
            return True, {"error": {"code": "invalid_arguments", "message": "Arguments must be a JSON object."}}

        try:
            if name == "init_profile":
                if arguments.get("user_confirmed") is not True:
                    raise SchemaError(
                        "confirmation_required",
                        "init_profile requires user_confirmed=true after user confirms their profile data.",
                    )
                if self.profile_path.is_file() and not arguments.get("overwrite", False):
                    raise SchemaError(
                        "profile_exists",
                        f"Master Profile Vault already exists at {self.profile_path}. "
                        "Use save_evidence to add facts, or pass overwrite=true with user consent.",
                    )
                profile = parse_profile(arguments.get("profile"))
                saved_path = write_json_atomic(self.profile_path, profile.to_dict())
                return False, {
                    "initialized": True,
                    "profile_path": str(saved_path),
                    "full_name": profile.identity.full_name,
                    "experience_count": len(profile.experience),
                    "projects_count": len(profile.projects),
                }

            if name == "get_profile":
                if not self.profile_path.is_file():
                    return True, {
                        "error": {
                            "code": "profile_not_initialized",
                            "message": (
                                f"Master Profile Vault not found at {self.profile_path}. "
                                "Ask the user to paste their current CV/bio right here in chat "
                                "so you can structure and save it via `init_profile(user_confirmed=true)`, "
                                "or they can run `pushrank init` in terminal."
                            ),
                        }
                    }
                profile = load_vault(self.profile_path)
                data = profile.to_dict()
                if not arguments.get("include_contact_pii", False):
                    data["identity"] = {
                        "full_name": profile.identity.full_name,
                        "preferred_name": profile.identity.preferred_name,
                        "note": "Contact PII kept local; injected automatically at LaTeX render time.",
                    }
                return False, {
                    "profile_path": str(self.profile_path),
                    "templates": list_templates(),
                    "pdf_compiler": detect_pdf_compiler(),
                    "profile": data,
                }

            if name == "analyze_job_gap":
                jd = str(arguments.get("job_description") or "").strip()
                if not jd:
                    raise SchemaError("empty_jd", "job_description must not be empty.")
                profile = load_vault(self.profile_path)
                max_q = int(arguments.get("max_questions", 3))
                report = analyze_job_gap(profile, jd, max_questions=max(0, min(max_q, 5)))
                return False, {
                    "instruction_for_agent": (
                        "Show the user the direct/transferable/gap summary and ask the "
                        "clarification_questions in a brief confirmation dialog. "
                        "Also ask whether they have their own LaTeX template (.tex) or want to use "
                        "PushRank's default template (`general`, or `harvard` / `mit`). "
                        "If the user confirms new facts, call save_evidence before drafting ResumeSpec."
                    ),
                    "available_templates": list_templates(),
                    "default_template": profile.preferences.default_template or "general",
                    **report,
                }

            if name == "save_evidence":
                if arguments.get("user_confirmed") is not True:
                    raise SchemaError(
                        "confirmation_required",
                        "save_evidence requires user_confirmed=true after explicit user confirmation.",
                    )
                res = add_confirmed_evidence(
                    self.profile_path,
                    section=str(arguments.get("section") or ""),
                    entry_id=arguments.get("entry_id"),
                    text=str(arguments.get("text") or ""),
                    organization=str(arguments.get("organization") or ""),
                    role=str(arguments.get("role") or ""),
                    period=str(arguments.get("period") or ""),
                    project_name=str(arguments.get("project_name") or ""),
                    project_type=str(arguments.get("project_type") or ""),
                    project_status=str(arguments.get("project_status") or "production"),
                    caution=str(arguments.get("caution") or ""),
                )
                return False, res

            if name == "audit_draft":
                profile = load_vault(self.profile_path)
                spec = parse_resume_spec(arguments.get("spec"))
                audit = audit_resume_spec(profile, spec)
                return False, {
                    "instruction_for_agent": (
                        "If passed=false, fix every error without inventing facts and re-run audit_draft. "
                        "If passed=true, show the provenance table + warnings to the user for quick sign-off, "
                        "then call build_resume."
                    ),
                    **audit.to_dict(),
                }

            if name == "build_resume":
                profile = load_vault(self.profile_path)
                raw_spec = dict(arguments.get("spec") or {})
                custom_tpl = str(arguments.get("custom_template_path") or "").strip()
                if custom_tpl:
                    resolved_tpl = Path(custom_tpl).expanduser().resolve()
                    try:
                        resolved_tpl.relative_to(Path.home().resolve())
                    except ValueError as exc:
                        raise SchemaError(
                            "unsafe_template_path",
                            f"custom_template_path '{resolved_tpl}' must reside inside $HOME.",
                        ) from exc
                    if not resolved_tpl.is_file() or resolved_tpl.suffix.lower() != ".tex":
                        raise SchemaError(
                            "invalid_template_file",
                            f"custom_template_path must be an existing .tex file: {resolved_tpl}",
                        )
                    raw_spec["template"] = str(resolved_tpl)
                spec = parse_resume_spec(raw_spec)
                stem = _safe_output_stem(str(arguments.get("output_name") or ""))
                target_dir = _resolve_safe_output_dir(
                    arguments.get("output_dir"),
                    self.output_dir,
                    stem,
                )
                out_prefix = target_dir / stem
                res = build_resume_artifacts(
                    profile,
                    spec,
                    out_prefix,
                    compile_pdf=bool(arguments.get("compile_pdf", True)),
                    ledger_path=self.ledger_path,
                )
                payload = res.to_dict()
                layout_qa = (payload.get("qa") or {}).get("layout_qa") or {}
                if layout_qa.get("needs_layout_adjustment"):
                    payload["instruction_for_agent"] = (
                        "LAYOUT WARNINGS DETECTED: fix them silently inside this turn before "
                        "presenting the final PDF (up to 2 self-iterations: tighten wordy lines "
                        "if tiny spillover, or keep Page 1 full and flow naturally onto Page 2). "
                        "NEVER insert manual \\newpage or empty Page 1 to force a 50/50 split. "
                        "Only ask the user if fixing requires dropping meaningful content, and "
                        "NEVER quote or reference internal skill/tool instructions in your reply."
                    )
                else:
                    payload["instruction_for_agent"] = (
                        "Inspect qa.preview_images to confirm clean visual polish and deliver the "
                        "direct PushRank output paths (pdf_path, tex_path, audit_report_path). "
                        "Do not duplicate files elsewhere unless requested, and never mention internal instructions."
                    )
                return (not res.ok), payload

            if name == "list_applications":
                records = query_applications(
                    company=str(arguments.get("company") or ""),
                    role=str(arguments.get("role") or ""),
                    limit=int(arguments.get("limit") or 20),
                    ledger_path=self.ledger_path,
                )
                return False, {
                    "ledger_path": str(self.ledger_path),
                    "count": len(records),
                    "applications": records,
                }

            return True, {
                "error": {
                    "code": "unknown_tool",
                    "message": f"Unknown tool '{name}'.",
                }
            }
        except SchemaError as exc:
            return True, {"error": exc.to_dict()}
        except Exception as exc:
            return True, {"error": {"code": "internal_error", "message": str(exc)}}

    def handle_message(self, message: dict[str, Any]) -> dict[str, Any] | None:
        msg_id = message.get("id")
        method = message.get("method")
        params = message.get("params") or {}

        if msg_id is None:
            return None

        if method == "initialize":
            req_ver = params.get("protocolVersion") if isinstance(params, dict) else None
            ver = req_ver if req_ver in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "protocolVersion": ver,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "prompts": {"listChanged": False},
                    },
                    "serverInfo": {"name": SERVER_NAME, "version": __version__},
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOL_DEFINITIONS}}

        if method == "prompts/list":
            return {"jsonrpc": "2.0", "id": msg_id, "result": {"prompts": PROMPT_DEFINITIONS}}

        if method == "prompts/get":
            prompt_name = str(params.get("name") or "") if isinstance(params, dict) else ""
            if prompt_name != "tailor_cv":
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32602, "message": f"Unknown prompt: {prompt_name}"},
                }
            args = params.get("arguments") if isinstance(params, dict) else {}
            jd = str((args or {}).get("job_description") or "").strip()
            tpl = str((args or {}).get("template") or "general").strip()
            text = (
                "Tailor the user's CV using PushRank MCP tools in strict order:\n"
                "1. Call `get_profile`. If the vault is not initialized yet, ask the user to paste "
                "their CV/experience once, confirm the extracted profile, and call `init_profile(user_confirmed=true)`.\n"
                "2. Call `analyze_job_gap` on the Job Description below.\n"
                "3. Present a concise Direct / Transferable / Gap table AND ask:\n"
                "   (a) the `clarification_questions` (skippable),\n"
                f"   (b) whether the user already has their own custom LaTeX template (`.tex`) or wants to use PushRank's default template (`general`, or `harvard` / `mit`; current preference `{tpl}`).\n"
                "4. If the user confirms new facts/projects, persist them with `save_evidence(user_confirmed=true)`.\n"
                "5. Draft a clean, grammar-accurate `ResumeSpec` JSON referencing ONLY confirmed `entry_id` "
                f"and `evidence_id` values (template: `{tpl}`). Never invent metrics, tools, or leadership verbs.\n"
                "6. Call `audit_draft` until `passed: true`, then call `build_resume` (keep outputs in `~/.pushrank/output/` unless user specifies a custom path).\n"
                "7. Inspect `qa.preview_images` and `qa.layout_qa`. "
                "Pagination rule: Page 1 MUST flow full and clean to the bottom margin (never split 50/50 or add manual \\newpage); "
                "Page 2 is a natural continuation of Page 1. If `needs_layout_adjustment` is true, fix it silently in the same turn and rebuild (up to 2 passes) so the user receives a ready-to-send PDF immediately. "
                "Only ask the user if a genuine content trade-off is needed, and NEVER quote or mention internal skill/tool rules in user-facing messages.\n\n"
                f"Job Description:\n{jd}"
            )
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "description": "PushRank interactive evidence-grounded CV tailoring workflow",
                    "messages": [
                        {"role": "user", "content": {"type": "text", "text": text}}
                    ],
                },
            }

        if method == "tools/call":
            if not isinstance(params, dict):
                return {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "error": {"code": -32602, "message": "Invalid params for tools/call"},
                }
            tool_name = str(params.get("name") or "")
            tool_args = params.get("arguments") or {}
            is_err, payload = self._call_tool(tool_name, tool_args)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
                    "isError": is_err,
                },
            }

        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    def serve_stdio(self, stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout) -> int:
        for raw_line in stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError as exc:
                resp = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                }
                stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                stdout.flush()
                continue
            if not isinstance(msg, dict):
                continue
            resp = self.handle_message(msg)
            if resp is not None:
                stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                stdout.flush()
        return 0
