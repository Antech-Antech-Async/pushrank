"""Universal Agent Skill (SKILL.md) + MCP config generator for the AI Agent ecosystem.

Inspired by `aldi-agent-career-kit`, generalized for any user with zero hardcoded personal data.
Supports Claude Desktop, Claude Code, Codex, Cursor, Windsurf, and T3 Code.
"""

from __future__ import annotations

import json
import re
import sys
import zipfile
from pathlib import Path
from typing import Any

SKILL_NAME = "pushrank-career-agent"

UNIVERSAL_SKILL_MD = """---
name: pushrank-career-agent
description: Tailor ATS-safe Harvard/MIT LaTeX CVs from a local Master Profile Vault using PushRank's deterministic anti-overclaim gate and gap confirmation workflow.
type: workflow
---

# PushRank Career Agent

## Purpose
Turn a pasted Job Description + the user's local Master Profile Vault (`~/.pushrank/profile.json`) into a clean, visually proportional, submission-ready LaTeX & PDF CV (`general` [default], `harvard`, or `mit`) without fabricating numbers, tools, employers, dates, or leadership authority.

## Workflow (Follow Strictly)
1. **Load Profile & Analyze Gaps:**
   - Via MCP: call `get_profile` and `analyze_job_gap(job_description=...)`.
   - Via CLI: run `pushrank profile` and `pushrank gap --jd <file>`.
   - If the vault is not initialized yet, ask the user to paste their current CV/experience once right in chat, confirm the structured profile, and call `init_profile(user_confirmed=true, profile=...)` (or run `pushrank init`).
2. **Present 3-Tier Mapping, Template Choice & Confirmation Dialog:**
   - Show a compact table classifying JD requirements as **Direct**, **Transferable** (project/leadership/conditional skill — never equate to full-time tenure), or **Gap**.
   - Ask at most **3 concise, skippable questions** for missing/transferable items: *"JD asks for X; do you have real work/project evidence to add, or should we skip it?"*
   - **Ask Template Preference (Own Template vs Default):** Ask whether the user has their own custom LaTeX template (`.tex` file — pass via `custom_template_path` in `build_resume`) or wants to use PushRank's default template (`general` — clean sans-serif layout, or `harvard` / `mit`). Prefer natural, readable pagination (2 pages is preferred over cramming into 1 cramped page).
3. **Persist Confirmed Evidence (Optional):**
   - Only when the user confirms new facts in the dialog, call `save_evidence(user_confirmed=true, ...)` so their Master Profile Vault grows smarter for future applications.
4. **Draft Structured `ResumeSpec` JSON (Never Hand-Edit Raw LaTeX):**
   - Select relevant `experience`, `leadership`, `projects`, `education_ids`, `honor_ids`, `credential_ids`, and `skills` by ID.
   - Write crisp, grammar-accurate bullets (`action + artifact/method + verified scope/outcome`; present tense for active roles, past tense for finished roles).
   - Every bullet MUST cite real confirmed `evidence_ids`.
   - Respect `caution` notes: never turn platform scope (`served X users`) into growth (`grew users to X`), never escalate `membantu`/`assisted`/`intern` into `led`/`managed`/`orchestrated`, never present a `concept`/`prototype` project as a commercial production launch, and respect `preferences.excluded`.
5. **Run Deterministic Audit Gate:**
   - Via MCP: call `audit_draft(spec=...)`.
   - Via CLI: run `pushrank audit --spec <draft.json>`.
   - If `passed: false`, fix every violation without inventing facts and re-audit.
6. **Build LaTeX + PDF & Verify Visual Proportion (Mandatory):**
   - Via MCP: call `build_resume(spec=..., output_name="<company>_<role>_<template>")`. Keep outputs in PushRank's default output folder (`~/.pushrank/output/<output_name>/`) unless the user explicitly asks for a different directory.
   - Via CLI: run `pushrank build --spec <draft.json> --template general --out ~/.pushrank/output/cv`.
   - **Check `qa.layout_qa` and open `qa.preview_images` (`_page-1.png`, `_page-2.png`):**
     - **Natural Continuation Rule:** On a 2-page CV, **Page 1 MUST flow full and cleanly down to the bottom margin**; Page 2 is a natural continuation of Page 1. **NEVER** insert manual `\newpage` or leave large whitespace at the bottom of Page 1 just to force a "50/50 balanced" look.
     - **Self-Heal Silently Before Replying:** If `qa.layout_qa.needs_layout_adjustment` is `true` (orphan heading, overfull hbox, cramped bottom edge, or tiny `<18%` trailing spillover on Page 2), fix the `ResumeSpec` silently in the same turn (e.g., tighten 2–3 wordy lines to fit 1 clean page, or expand verified project detail so Page 2 continues naturally) and re-run `audit_draft` -> `build_resume` (max 2 passes) before delivering the finished PDF.
     - **Never Leak Internal Rules:** Only ask the user when a genuine content trade-off requires their choice, and speak naturally — **never** quote, link, or cite `SKILL.md` or internal tool instructions to the user.
   - Deliver the direct PushRank output paths (`.pdf`, `.tex`, `_audit.md`, and `_page-*.png` previews). Never claim PDF compiled if `pdf_compiled: false`.
"""

OPENAI_AGENT_YAML = """interface:
  display_name: "PushRank Career Agent"
  short_description: "Evidence-grounded LaTeX/PDF CV tailoring powered by PushRank Vault & Audit Gate"
  default_prompt: "Use $pushrank-career-agent to tailor my CV for this job description using my PushRank Master Profile."
"""


def build_mcp_config_snippet(
    *,
    profile_path: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    args = ["-m", "pushrank", "mcp"]
    if profile_path:
        args.extend(["--profile", str(profile_path)])
    if output_dir:
        args.extend(["--output-dir", str(output_dir)])
    return {
        "mcpServers": {
            "pushrank": {
                "command": sys.executable,
                "args": args,
            }
        }
    }


def export_skill_directory(
    dest_root: Path,
    *,
    claude_filename: bool = False,
    codex_format: bool = False,
) -> Path:
    """Write a clean, portable universal `pushrank-career-agent` skill directory."""
    skill_dir = dest_root / SKILL_NAME
    (skill_dir / "agents").mkdir(parents=True, exist_ok=True)
    entry_name = "Skill.md" if claude_filename else "SKILL.md"
    content = (
        UNIVERSAL_SKILL_MD.replace(
            "type: workflow\n---",
            "metadata:\n  type: workflow\n---",
        )
        if codex_format
        else UNIVERSAL_SKILL_MD
    )
    (skill_dir / entry_name).write_text(content, encoding="utf-8")
    (skill_dir / "agents" / "openai.yaml").write_text(OPENAI_AGENT_YAML, encoding="utf-8")
    return skill_dir


def install_mcp_config_json(
    config_path: Path,
    *,
    profile_path: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Safely merge `mcpServers.pushrank` into a JSON MCP config file (Claude Desktop / Cursor)."""
    resolved = config_path.expanduser()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, Any] = {}
    if resolved.is_file():
        raw = resolved.read_text(encoding="utf-8").strip()
        if raw:
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError(f"Existing MCP config at {resolved} is not a JSON object.")
            existing = parsed

    snippet = build_mcp_config_snippet(profile_path=profile_path, output_dir=output_dir)
    servers = existing.setdefault("mcpServers", {})
    if not isinstance(servers, dict):
        raise ValueError(f"'mcpServers' in {resolved} is not a JSON object.")
    servers["pushrank"] = snippet["mcpServers"]["pushrank"]

    tmp = resolved.with_suffix(resolved.suffix + ".tmp")
    tmp.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(resolved)
    return {"installed": True, "config_path": str(resolved), "server": "pushrank"}


def install_mcp_config_codex_toml(
    config_path: Path,
    *,
    profile_path: Path | None = None,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Safely add or update `[mcp_servers.pushrank]` in Codex `~/.codex/config.toml`."""
    resolved = config_path.expanduser()
    resolved.parent.mkdir(parents=True, exist_ok=True)
    snippet = build_mcp_config_snippet(profile_path=profile_path, output_dir=output_dir)["mcpServers"]["pushrank"]
    args_toml = ", ".join(json.dumps(a) for a in snippet["args"])
    block = (
        "[mcp_servers.pushrank]\n"
        f"command = {json.dumps(snippet['command'])}\n"
        f"args = [{args_toml}]\n"
    )

    existing = resolved.read_text(encoding="utf-8") if resolved.is_file() else ""
    section_re = re.compile(r"(?ms)^\[mcp_servers\.pushrank\]\n.*?(?=^\[|\Z)")
    if section_re.search(existing):
        updated = section_re.sub(block, existing, count=1)
    else:
        sep = "\n\n" if existing and not existing.endswith("\n\n") else ("\n" if existing and not existing.endswith("\n") else "")
        updated = existing + sep + block

    tmp = resolved.with_suffix(resolved.suffix + ".tmp")
    tmp.write_text(updated, encoding="utf-8")
    tmp.replace(resolved)
    return {"installed": True, "config_path": str(resolved), "server": "pushrank"}


def package_skill_zips(dist_dir: Path) -> dict[str, str]:
    """Build deterministic Claude & Codex distributable skill ZIPs (zero PII, stdlib only)."""
    dist_dir.mkdir(parents=True, exist_ok=True)
    codex_zip = dist_dir / f"{SKILL_NAME}-codex.zip"
    claude_zip = dist_dir / f"{SKILL_NAME}-claude.zip"

    # Codex expects metadata.type instead of top-level type
    codex_md = UNIVERSAL_SKILL_MD.replace(
        "type: workflow\n---",
        "metadata:\n  type: workflow\n---",
    )

    with zipfile.ZipFile(codex_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{SKILL_NAME}/SKILL.md", codex_md)
        zf.writestr(f"{SKILL_NAME}/agents/openai.yaml", OPENAI_AGENT_YAML)

    with zipfile.ZipFile(claude_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{SKILL_NAME}/Skill.md", UNIVERSAL_SKILL_MD)
        zf.writestr(f"{SKILL_NAME}/agents/openai.yaml", OPENAI_AGENT_YAML)

    return {
        "codex_zip": str(codex_zip),
        "claude_zip": str(claude_zip),
        "mcp_snippet_json": json.dumps(build_mcp_config_snippet(), indent=2),
    }
