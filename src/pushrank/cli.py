"""PushRank CLI — local Master Profile Vault, interactive BYOK tailor, Audit Gate, LaTeX/PDF builder, and MCP server."""

from __future__ import annotations

import argparse
import difflib
import getpass
import json
import os
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any, Sequence

from pushrank import __version__
from pushrank.auditor import audit_resume_spec
from pushrank.byok import (
    DEFAULT_BYOK_ENV_FILE,
    OLLAMA_DEFAULT_MODEL,
    OLLAMA_ENDPOINT,
    OPENROUTER_DEFAULT_MODEL,
    OPENROUTER_ENDPOINT,
    build_byok_config,
    propose_resume_spec_via_byok,
    write_byok_env,
)
from pushrank.latex import (
    build_resume_artifacts,
    detect_pdf_compiler,
    list_templates,
)
from pushrank.ledger import query_applications, resolve_ledger_path
from pushrank.matcher import analyze_job_gap
from pushrank.mcp_server import PushRankMcpServer
from pushrank.schema import (
    SCHEMA_VERSION,
    SchemaError,
    load_json_file,
    parse_profile,
    parse_resume_spec,
    write_json_atomic,
)
from pushrank.skill_kit import (
    build_mcp_config_snippet,
    export_skill_directory,
    install_mcp_config_codex_toml,
    install_mcp_config_json,
    package_skill_zips,
)
from pushrank.vault import (
    add_confirmed_evidence,
    build_synthetic_sample_profile,
    load_vault,
    resolve_profile_path,
)


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _import_plain_cv_to_profile(raw_text: str, *, full_name: str, email: str) -> dict[str, Any]:
    """Smart plain-text CV starter that separates header lines from experience bullets."""
    lines = [ln.strip() for ln in (raw_text or "").splitlines() if ln.strip()]
    email_found = email
    if not email_found:
        m = re.search(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", raw_text)
        email_found = m.group(0) if m else ""

    name_found = full_name
    if not name_found and lines:
        first = re.sub(r"^#+\s*", "", lines[0]).strip()
        if len(first) <= 60 and "@" not in first:
            name_found = first
    if not name_found:
        name_found = "Candidate Name"

    bullets: list[dict[str, Any]] = []
    for raw_ln in lines:
        if "@" in raw_ln or raw_ln.startswith("#") or raw_ln == name_found:
            continue
        if raw_ln.endswith(":") and len(raw_ln) < 40:
            continue
        cleaned = re.sub(r"^(?:[-*•]+|\d+[.)])\s*", "", raw_ln).strip()
        if len(cleaned) < 15:
            continue
        bullets.append(
            {
                "id": f"exp-1-ev-{len(bullets) + 1}",
                "text": cleaned,
                "source": "imported_cv",
                "confirmed": True,
                "version": 1,
            }
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "snapshot_date": date.today().isoformat(),
        "identity": {
            "full_name": name_found,
            "preferred_name": name_found.split()[0],
            "location": "",
            "email": email_found,
            "phone": "",
            "linkedin": "",
            "portfolio": "",
            "github": "",
        },
        "positioning": "",
        "education": [],
        "experience": [
            {
                "id": "exp-1",
                "organization": "Current / Recent Organization",
                "role": "Current / Recent Role",
                "period": "2024 -- Present",
                "location": "",
                "caution": "Update organization, role, and period in profile.json before submission.",
                "source": "imported_cv",
                "evidence": bullets,
            }
        ]
        if bullets
        else [],
        "leadership": [],
        "projects": [],
        "skills": {"categories": {}, "conditional": []},
        "credentials": [],
        "honors": [],
        "languages": [],
        "unknown_biodata": [],
        "preferences": {
            "conversation_language": "id",
            "cv_language": "en",
            "default_template": "general",
            "pages": 2,
            "paper_size": "letter",
            "excluded": [],
        },
        "sources": {"imported_cv": "Imported via pushrank init --from-cv"},
    }


def _cmd_init(args: argparse.Namespace) -> int:
    target = resolve_profile_path(args.profile)
    if target.is_file() and not args.force:
        print(
            json.dumps(
                {
                    "error": {
                        "code": "profile_exists",
                        "message": f"Profile already exists at {target}. Pass --force to overwrite.",
                    }
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return 1

    if args.sample:
        data = build_synthetic_sample_profile()
    elif args.from_cv:
        cv_text = Path(args.from_cv).read_text(encoding="utf-8")
        data = _import_plain_cv_to_profile(
            cv_text,
            full_name=args.name or "",
            email=args.email or "",
        )
    elif sys.stdin.isatty() and not args.non_interactive:
        print("PushRank Master Profile Vault Setup (stored locally, never uploaded)")
        full_name = input("Full Name: ").strip() or "Candidate Name"
        email = input("Email (optional, never sent to LLMs): ").strip()
        location = input("City, Country (optional): ").strip()
        org = input("Most recent company/organization: ").strip()
        role = input("Most recent role/title: ").strip()
        period = input("Period (e.g. Jan 2024 -- Present): ").strip() or "2024 -- Present"
        fact = input("One verified achievement/bullet from that role: ").strip()
        template = input("Default LaTeX template [general/harvard/mit] (default: general): ").strip().lower() or "general"

        data = build_synthetic_sample_profile()
        data["identity"] = {
            "full_name": full_name,
            "preferred_name": full_name.split()[0],
            "location": location,
            "email": email,
            "phone": "",
            "linkedin": "",
            "portfolio": "",
            "github": "",
        }
        data["positioning"] = ""
        data["education"] = []
        data["leadership"] = []
        data["projects"] = []
        data["honors"] = []
        data["credentials"] = []
        data["languages"] = []
        data["skills"] = {"categories": {}, "conditional": []}
        data["preferences"]["default_template"] = template if template in {"general", "harvard", "mit"} else "general"
        data["preferences"]["excluded"] = []
        data["experience"] = (
            [
                {
                    "id": "exp-1",
                    "organization": org,
                    "role": role,
                    "period": period,
                    "location": location,
                    "caution": "",
                    "source": "user_init",
                    "evidence": [
                        {
                            "id": "exp-1-ev-1",
                            "text": fact,
                            "source": "user_init",
                            "confirmed": True,
                            "version": 1,
                        }
                    ]
                    if fact
                    else [],
                }
            ]
            if (org and role)
            else []
        )
        data["sources"] = {"user_init": "Entered interactively via pushrank init"}
    else:
        data = build_synthetic_sample_profile()

    parse_profile(data)
    saved = write_json_atomic(target, data)
    _print_json(
        {
            "initialized": True,
            "profile_path": str(saved),
            "full_name": data["identity"]["full_name"],
            "experience_entries": len(data.get("experience", [])),
            "projects": len(data.get("projects", [])),
            "next_steps": [
                "Inspect/edit your local vault: " + str(saved),
                "Connect to Claude/Cursor/Codex: pushrank setup-agent",
                "Or tailor directly via CLI: pushrank tailor --jd job.txt --template harvard --out ./cv",
            ],
        }
    )
    return 0


def _cmd_profile(args: argparse.Namespace) -> int:
    path = resolve_profile_path(args.profile)
    profile = load_vault(path)
    ev_idx = profile.all_evidence_index()
    _print_json(
        {
            "profile_path": str(path),
            "full_name": profile.identity.full_name,
            "snapshot_date": profile.snapshot_date,
            "counts": {
                "experience": len(profile.experience),
                "leadership": len(profile.leadership),
                "projects": len(profile.projects),
                "education": len(profile.education),
                "evidence_facts": len(ev_idx),
                "confirmed_facts": sum(1 for _, _, e in ev_idx.values() if e.confirmed),
            },
            "preferences": profile.preferences.to_dict(),
        }
    )
    return 0


def _cmd_gap(args: argparse.Namespace) -> int:
    profile = load_vault(resolve_profile_path(args.profile))
    jd_text = Path(args.jd).read_text(encoding="utf-8") if args.jd else (args.jd_text or "")
    if not jd_text.strip():
        raise SchemaError("empty_jd", "Provide --jd <file> or --jd-text <text>.")
    report = analyze_job_gap(profile, jd_text, max_questions=args.max_questions)
    _print_json(report)
    return 0


def _cmd_audit(args: argparse.Namespace) -> int:
    profile = load_vault(resolve_profile_path(args.profile))
    spec = parse_resume_spec(load_json_file(Path(args.spec)))
    report = audit_resume_spec(profile, spec)
    _print_json(report.to_dict())
    return 0 if report.passed else 1


def _cmd_build(args: argparse.Namespace) -> int:
    profile = load_vault(resolve_profile_path(args.profile))
    raw_spec = load_json_file(Path(args.spec))
    if args.template:
        raw_spec["template"] = args.template
    if args.paper:
        raw_spec["paper_size"] = args.paper
    spec = parse_resume_spec(raw_spec)
    res = build_resume_artifacts(
        profile,
        spec,
        Path(args.out),
        compile_pdf=not args.no_pdf,
    )
    _print_json(res.to_dict())
    return 0 if res.ok else 1


def _cmd_templates(args: argparse.Namespace) -> int:
    _ = args
    _print_json({"templates": list_templates(), "pdf_compiler": detect_pdf_compiler()})
    return 0


def _cmd_history(args: argparse.Namespace) -> int:
    ledger = resolve_ledger_path(args.ledger)
    records = query_applications(
        company=args.company or "",
        role=args.role or "",
        limit=args.limit,
        ledger_path=ledger,
    )
    _print_json(
        {
            "ledger_path": str(ledger),
            "count": len(records),
            "applications": records,
        }
    )
    return 0


def _cmd_setup_byok(args: argparse.Namespace) -> int:
    provider = (args.provider or "openrouter").strip().lower()
    default_ep = OPENROUTER_ENDPOINT if provider == "openrouter" else (OLLAMA_ENDPOINT if provider == "ollama" else "")
    default_model = OPENROUTER_DEFAULT_MODEL if provider == "openrouter" else (OLLAMA_DEFAULT_MODEL if provider == "ollama" else "")
    endpoint = (args.endpoint or default_ep).strip()
    model = (args.model or default_model).strip()
    if not endpoint or not model:
        raise SchemaError("byok_incomplete", "Provide --endpoint and --model for custom providers.")

    api_key = ""
    if provider != "ollama":
        env_var = args.api_key_env or "OPENROUTER_API_KEY"
        api_key = (os.environ.get(env_var) or os.environ.get("PUSHRANK_BYOK_API_KEY") or "").strip()
        if not api_key and sys.stdin.isatty():
            api_key = getpass.getpass(f"Enter API key for {provider} (hidden): ").strip()
        if not api_key:
            raise SchemaError(
                "missing_api_key",
                f"Set {env_var} or run interactively in a terminal.",
            )

    target = Path(args.env_file).expanduser() if args.env_file else DEFAULT_BYOK_ENV_FILE
    saved = write_byok_env(
        target,
        provider=provider,
        endpoint_url=endpoint,
        model=model,
        api_key=api_key,
        timeout_seconds=float(args.timeout),
    )
    _print_json(
        {
            "saved": True,
            "env_file": str(saved),
            "permissions": "0600",
            "provider": provider,
            "endpoint": endpoint,
            "model": model,
            "api_key_present": bool(api_key),
        }
    )
    return 0


def _cmd_tailor(args: argparse.Namespace) -> int:
    """Interactive CLI pipeline: Gap analysis -> terminal confirmation dialog -> BYOK draft -> Audit -> LaTeX/PDF."""
    profile_path = resolve_profile_path(args.profile)
    profile = load_vault(profile_path)
    jd_text = Path(args.jd).read_text(encoding="utf-8") if args.jd else (args.jd_text or "")
    if not jd_text.strip():
        raise SchemaError("empty_jd", "Provide --jd <file> or --jd-text <text>.")

    gap = analyze_job_gap(profile, jd_text, max_questions=3)
    summary = gap["summary"]
    print(
        f"\n[PushRank] JD Analysis: {summary['direct']} direct | "
        f"{summary['transferable']} transferable | {summary['gap']} gap(s)",
        file=sys.stderr,
    )
    if gap["missing_tools"]:
        print(f"[PushRank] Missing JD tools not in Vault: {', '.join(gap['missing_tools'])}", file=sys.stderr)

    # Interactive terminal confirmation dialog for gaps
    if not args.non_interactive and sys.stdin.isatty() and gap["clarification_questions"]:
        print("\n--- Clarification Dialog (press Enter to skip any gap) ---", file=sys.stderr)
        default_exp_id = profile.experience[0].id if profile.experience else None
        for q in gap["clarification_questions"]:
            print(f"\n[{q['tier'].upper()}] {q['prompt']}", file=sys.stderr)
            ans = input("Your confirmed evidence (or Enter to skip): ").strip()
            if ans:
                if default_exp_id:
                    add_confirmed_evidence(
                        profile_path,
                        section="experience",
                        entry_id=default_exp_id,
                        text=ans,
                        source="cli_clarification",
                    )
                    print(f"  -> Saved confirmed fact to {default_exp_id} in Vault.", file=sys.stderr)
                else:
                    add_confirmed_evidence(
                        profile_path,
                        section="projects",
                        entry_id=None,
                        project_name="Verified Project Evidence",
                        text=ans,
                        source="cli_clarification",
                    )
                    print("  -> Saved confirmed fact as new project in Vault.", file=sys.stderr)
        profile = load_vault(profile_path)
        gap = analyze_job_gap(profile, jd_text, max_questions=3)

    env_file = Path(args.env_file).expanduser() if args.env_file else DEFAULT_BYOK_ENV_FILE
    cfg = build_byok_config(env_file=env_file, model_override=args.model)

    approved_send = bool(args.approve_send)
    if not approved_send and not args.non_interactive and sys.stdin.isatty():
        print(
            f"\n[BYOK Consent] Destination: {cfg.endpoint_url} (model: {cfg.model})\n"
            "Contact PII (name, email, phone, links) is EXCLUDED from outbound payload.\n"
            "Proceed to generate ResumeSpec? [y/N]: ",
            end="",
            file=sys.stderr,
        )
        approved_send = input().strip().lower() in {"y", "yes"}

    if not approved_send:
        _print_json(
            {
                "status": "consent_declined",
                "outbound_calls": 0,
                "gap_analysis": gap,
                "message": "Pass --approve-send (or confirm 'y' interactively) to call your BYOK model.",
            }
        )
        return 0

    default_tpl = profile.preferences.default_template or "general"
    template = args.template
    if not template:
        if not args.non_interactive and sys.stdin.isatty():
            avail = ", ".join(t["name"] for t in list_templates())
            print(
                f"\n[PushRank] Template selection (available: {avail})\n"
                f"Do you have your own custom .tex template path, or use default '{default_tpl}'? "
                f"[Enter = {default_tpl}, or type template name / path to .tex]: ",
                end="",
                file=sys.stderr,
            )
            chosen = input().strip()
            template = chosen or default_tpl
        else:
            template = default_tpl
    spec, meta = propose_resume_spec_via_byok(
        profile,
        jd_text,
        gap,
        config=cfg,
        template=template,
        paper_size=args.paper or profile.preferences.paper_size,
        target_pages=args.pages or profile.preferences.pages,
        target_role=args.role or "Target Role",
        target_company=args.company or "",
    )

    spec_out = Path(args.out).with_suffix(".spec.json")
    write_json_atomic(spec_out, spec.to_dict())

    res = build_resume_artifacts(
        profile,
        spec,
        Path(args.out),
        compile_pdf=not args.no_pdf,
    )
    out = res.to_dict()
    out["spec_path"] = str(spec_out)
    out["byok_meta"] = meta
    _print_json(out)
    return 0 if res.ok else 1


def _cmd_mcp(args: argparse.Namespace) -> int:
    server = PushRankMcpServer(
        profile_path=Path(args.profile) if args.profile else None,
        output_dir=Path(args.output_dir) if args.output_dir else None,
    )
    return server.serve_stdio()


def _cmd_setup_agent(args: argparse.Namespace) -> int:
    target = (args.target or "mcp").strip().lower()
    profile_path = Path(args.profile) if args.profile else None
    out_dir = Path(args.output_dir) if args.output_dir else None

    if target == "mcp":
        _print_json(build_mcp_config_snippet(profile_path=profile_path, output_dir=out_dir))
        return 0

    if target == "zips":
        dist = Path(args.dest or "./dist")
        _print_json(package_skill_zips(dist))
        return 0

    if target == "cursor":
        cfg_path = Path(args.mcp_config).expanduser() if args.mcp_config else (Path.home() / ".cursor" / "mcp.json")
        if args.apply:
            res = install_mcp_config_json(cfg_path, profile_path=profile_path, output_dir=out_dir)
            _print_json(res)
        else:
            _print_json(
                {
                    "dry_run": True,
                    "target_config": str(cfg_path),
                    "hint": "Re-run with --apply to register PushRank MCP automatically.",
                    "mcp_config": build_mcp_config_snippet(profile_path=profile_path, output_dir=out_dir),
                }
            )
        return 0

    mcp_installed = None
    if target == "codex":
        dest = Path(args.dest).expanduser() if args.dest else (Path.home() / ".codex" / "skills")
        installed = export_skill_directory(dest, claude_filename=False, codex_format=True)
        if args.apply:
            cfg_path = Path(args.mcp_config).expanduser() if args.mcp_config else (Path.home() / ".codex" / "config.toml")
            mcp_installed = install_mcp_config_codex_toml(
                cfg_path, profile_path=profile_path, output_dir=out_dir
            )
    elif target == "claude":
        dest = Path(args.dest).expanduser() if args.dest else (Path.home() / ".claude" / "skills")
        installed = export_skill_directory(dest, claude_filename=True)
        if args.apply:
            default_claude = (
                Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
                if sys.platform == "darwin"
                else Path.home() / ".config" / "Claude" / "claude_desktop_config.json"
            )
            cfg_path = Path(args.mcp_config).expanduser() if args.mcp_config else default_claude
            mcp_installed = install_mcp_config_json(
                cfg_path, profile_path=profile_path, output_dir=out_dir
            )
    else:
        dest = Path(args.dest).expanduser() if args.dest else (Path.home() / ".pushrank" / "skills")
        installed = export_skill_directory(dest, claude_filename=False)

    _print_json(
        {
            "installed_skill_dir": str(installed),
            "mcp_installed": mcp_installed,
            "mcp_config": build_mcp_config_snippet(profile_path=profile_path, output_dir=out_dir),
        }
    )
    return 0


def _cmd_doctor(args: argparse.Namespace) -> int:
    profile_path = resolve_profile_path(args.profile)
    byok_info: dict[str, Any]
    try:
        cfg = build_byok_config()
        byok_info = {
            "configured": True,
            "provider": cfg.provider,
            "model": cfg.model,
            "is_local": cfg.is_local,
        }
    except ValueError:
        byok_info = {
            "configured": False,
            "note": "Optional — not needed for MCP / AI Agent mode; run `pushrank setup-byok` only for standalone CLI `tailor`.",
        }

    _print_json(
        {
            "package": "pushrank",
            "version": __version__,
            "license": "Apache-2.0",
            "python": sys.version.split()[0],
            "profile_vault": {
                "path": str(profile_path),
                "exists": profile_path.is_file(),
            },
            "templates": [t["name"] for t in list_templates()],
            "pdf_compiler": detect_pdf_compiler(),
            "cli_byok": byok_info,
        }
    )
    return 0


PYPI_JSON_URL = "https://pypi.org/pypi/pushrank/json"
DOCS_URL = "https://push-rank.com/docs"
ISSUES_URL = "https://github.com/Antech-Antech-Async/pushrank/issues"

_EPILOG = f"""\
getting started:
  pushrank init --sample                            create a sample Master Profile Vault
  pushrank setup-agent --target claude --apply      wire PushRank into Claude Desktop (MCP)
  pushrank doctor                                   check your environment

common commands:
  pushrank gap --jd job.txt                         classify JD requirements: direct / transferable / gap
  pushrank audit --spec draft.json                  run the anti-overclaim Audit Gate
  pushrank build --spec draft.json --out ./out/cv   audit, render LaTeX, compile PDF

more:
  pushrank help <command>                           detailed help for one command
  pushrank version --check                          check PyPI for a newer release
  pushrank completion zsh                           print a shell tab-completion script

docs: {DOCS_URL}
issues: {ISSUES_URL}
"""


def _parse_version(raw: str) -> tuple[int, ...]:
    """Order PEP 440 versions like 0.2.0a2 < 0.2.0b1 < 0.2.0rc1 < 0.2.0 without `packaging`."""
    match = re.match(r"^(\d+(?:\.\d+)*)(?:(a|b|rc)(\d+))?", raw.strip())
    if not match:
        return (0,)
    release = [int(part) for part in match.group(1).split(".")]
    release += [0] * (3 - len(release))
    stage_rank = {"a": 0, "b": 1, "rc": 2}.get(match.group(2) or "", 3)
    return (*release, stage_rank, int(match.group(3) or 0))


def _latest_pypi_version(timeout: float = 5.0) -> str:
    from urllib.request import Request, urlopen

    req = Request(PYPI_JSON_URL, headers={"Accept": "application/json", "User-Agent": "pushrank-cli"})
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https URL)
        data = json.loads(resp.read().decode("utf-8"))
    versions = [v for v, files in data.get("releases", {}).items() if files and not all(f.get("yanked") for f in files)]
    if not versions:
        return data["info"]["version"]
    return max(versions, key=_parse_version)


def _cmd_version(args: argparse.Namespace) -> int:
    info: dict[str, Any] = {
        "package": "pushrank",
        "version": __version__,
        "python": sys.version.split()[0],
    }
    if args.check:
        try:
            latest = _latest_pypi_version()
        except Exception as exc:  # network errors, PyPI downtime, offline machines
            info["latest"] = None
            info["check_error"] = str(exc)
        else:
            info["latest"] = latest
            info["update_available"] = _parse_version(latest) > _parse_version(__version__)

    if args.json:
        _print_json(info)
        return 1 if args.check and info.get("latest") is None else 0

    print(f"pushrank {__version__} (Python {info['python']})")
    if args.check:
        if info.get("latest") is None:
            print(f"Could not reach PyPI: {info['check_error']}", file=sys.stderr)
            return 1
        if info["update_available"]:
            print(f"A newer version is available: {info['latest']}")
            print("Upgrade with: pip install --upgrade --pre pushrank")
        else:
            print("You are on the latest version.")
    return 0


def _subcommands(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return dict(action.choices)
    return {}


def _suggest(name: str, choices: Sequence[str]) -> str:
    close = difflib.get_close_matches(name, list(choices), n=1, cutoff=0.6)
    return f" Did you mean '{close[0]}'?" if close else ""


def _cmd_help(args: argparse.Namespace) -> int:
    parser = build_parser()
    commands = _subcommands(parser)
    if not args.topic:
        parser.print_help()
        return 0
    if args.topic not in commands:
        print(
            f"pushrank: unknown command '{args.topic}'.{_suggest(args.topic, commands)}\n"
            "Run 'pushrank help' to see all commands.",
            file=sys.stderr,
        )
        return 2
    commands[args.topic].print_help()
    return 0


def _completion_script(shell: str) -> str:
    parser = build_parser()
    commands = _subcommands(parser)
    names = " ".join(commands)
    cases = []
    for name, sub in commands.items():
        opts = sorted({opt for action in sub._actions for opt in action.option_strings})
        if name == "help":
            words = names
        elif name == "completion":
            words = "bash zsh " + " ".join(opts)
        else:
            words = " ".join(opts)
        cases.append(f'        {name}) words="{words}" ;;')
    body = "\n".join(cases)
    rc_file = "~/.zshrc" if shell == "zsh" else "~/.bashrc"
    install_line = f"echo 'eval \"$(pushrank completion {shell})\"' >> {rc_file}"
    script = f"""\
# pushrank {shell} completion. Install with:
#   {install_line}
_pushrank() {{
    local cur cmd words
    cur="${{COMP_WORDS[COMP_CWORD]}}"
    if [[ $COMP_CWORD -eq 1 ]]; then
        COMPREPLY=( $(compgen -W "{names} --help --version" -- "$cur") )
        return
    fi
    cmd="${{COMP_WORDS[1]}}"
    case "$cmd" in
{body}
        *) words="" ;;
    esac
    if [[ "$cur" == -* || "$cmd" == help || "$cmd" == completion ]]; then
        COMPREPLY=( $(compgen -W "$words" -- "$cur") )
    fi
}}
complete -o default -F _pushrank pushrank
"""
    if shell == "zsh":
        script = "autoload -U +X compinit && compinit\nautoload -U +X bashcompinit && bashcompinit\n" + script
    return script


def _cmd_completion(args: argparse.Namespace) -> int:
    sys.stdout.write(_completion_script(args.shell))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pushrank",
        description="PushRank — Agent-native, evidence-grounded CV tailoring engine, MCP server & LaTeX/PDF builder",
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"pushrank {__version__} (Python {sys.version.split()[0]})",
        help="Show the installed version and exit",
    )
    sub = parser.add_subparsers(dest="command", title="commands", metavar="<command>")

    p_init = sub.add_parser("init", help="Initialize local Master Profile Vault (~/.pushrank/profile.json)")
    p_init.add_argument("--profile", help="Custom profile.json path")
    p_init.add_argument("--sample", action="store_true", help="Seed with a 100% synthetic sample profile")
    p_init.add_argument("--from-cv", help="Bootstrap vault from a plain-text/Markdown CV file")
    p_init.add_argument("--name", help="Candidate full name (used with --from-cv)")
    p_init.add_argument("--email", help="Candidate email (used with --from-cv)")
    p_init.add_argument("--non-interactive", action="store_true", help="Skip interactive prompts")
    p_init.add_argument("--force", action="store_true", help="Overwrite existing profile.json")
    p_init.set_defaults(func=_cmd_init)

    p_prof = sub.add_parser("profile", help="Inspect Master Profile Vault summary")
    p_prof.add_argument("--profile", help="Custom profile.json path")
    p_prof.set_defaults(func=_cmd_profile)

    p_gap = sub.add_parser("gap", help="Run 3-tier JD gap analysis (direct | transferable | gap)")
    p_gap.add_argument("--profile", help="Custom profile.json path")
    p_gap.add_argument("--jd", help="Path to job description text file")
    p_gap.add_argument("--jd-text", help="Inline job description text")
    p_gap.add_argument("--max-questions", type=int, default=3)
    p_gap.set_defaults(func=_cmd_gap)

    p_aud = sub.add_parser("audit", help="Run deterministic anti-overclaim Audit Gate on a ResumeSpec JSON")
    p_aud.add_argument("--profile", help="Custom profile.json path")
    p_aud.add_argument("--spec", required=True, help="Path to ResumeSpec JSON")
    p_aud.set_defaults(func=_cmd_audit)

    p_bld = sub.add_parser("build", help="Audit ResumeSpec -> render Harvard/MIT/General LaTeX -> compile PDF")
    p_bld.add_argument("--profile", help="Custom profile.json path")
    p_bld.add_argument("--spec", required=True, help="Path to ResumeSpec JSON")
    p_bld.add_argument("--template", help="Template name (general | harvard | mit) or path to custom .tex file")
    p_bld.add_argument("--paper", choices=("letter", "a4"), help="Override paper size")
    p_bld.add_argument("--out", required=True, help="Output path prefix (e.g. ./output/cv_acme)")
    p_bld.add_argument("--no-pdf", action="store_true", help="Write .tex and _audit.md only (skip PDF compile)")
    p_bld.set_defaults(func=_cmd_build)

    p_tpl = sub.add_parser("templates", help="List built-in and local custom LaTeX templates")
    p_tpl.set_defaults(func=_cmd_templates)

    p_hist = sub.add_parser("history", help="Inspect Application Ledger snapshots for interview preparation")
    p_hist.add_argument("--company", help="Filter by target company substring")
    p_hist.add_argument("--role", help="Filter by target role substring")
    p_hist.add_argument("--limit", type=int, default=20, help="Maximum applications to return")
    p_hist.add_argument("--ledger", help="Custom ledger.json path")
    p_hist.set_defaults(func=_cmd_history)

    p_tailor = sub.add_parser(
        "tailor",
        help="Standalone CLI interactive flow: gap dialog -> BYOK OpenRouter -> Audit -> LaTeX/PDF",
    )
    p_tailor.add_argument("--profile", help="Custom profile.json path")
    p_tailor.add_argument("--jd", help="Path to job description text file")
    p_tailor.add_argument("--jd-text", help="Inline job description text")
    p_tailor.add_argument("--role", help="Target role title")
    p_tailor.add_argument("--company", help="Target company name")
    p_tailor.add_argument("--template", help="Template name (general | harvard | mit) or path to custom .tex file")
    p_tailor.add_argument("--paper", choices=("letter", "a4"))
    p_tailor.add_argument("--pages", type=int)
    p_tailor.add_argument("--out", required=True, help="Output path prefix (e.g. ./output/cv)")
    p_tailor.add_argument("--model", help="Override BYOK model slug")
    p_tailor.add_argument("--env-file", help="Custom BYOK env file path")
    p_tailor.add_argument("--approve-send", action="store_true", help="Explicit consent to send sanitized payload")
    p_tailor.add_argument("--non-interactive", action="store_true")
    p_tailor.add_argument("--no-pdf", action="store_true")
    p_tailor.set_defaults(func=_cmd_tailor)

    p_byok = sub.add_parser("setup-byok", help="Configure optional OpenRouter/Ollama BYOK for standalone CLI tailor")
    p_byok.add_argument("--provider", default="openrouter")
    p_byok.add_argument("--endpoint")
    p_byok.add_argument("--model")
    p_byok.add_argument("--api-key-env", default="OPENROUTER_API_KEY")
    p_byok.add_argument("--timeout", type=float, default=60.0)
    p_byok.add_argument("--env-file")
    p_byok.set_defaults(func=_cmd_setup_byok)

    p_mcp = sub.add_parser("mcp", help="Run PushRank MCP stdio server (zero BYOK needed in agent mode)")
    p_mcp.add_argument("--profile", help="Custom profile.json path")
    p_mcp.add_argument("--output-dir", help="Directory for generated .tex/.pdf outputs")
    p_mcp.set_defaults(func=_cmd_mcp)

    p_agent = sub.add_parser("setup-agent", help="Print or auto-install MCP config & universal SKILL.md for AI agents")
    p_agent.add_argument("--target", choices=("mcp", "codex", "claude", "cursor", "local", "zips"), default="mcp")
    p_agent.add_argument("--apply", action="store_true", help="Also register PushRank MCP server in the host config")
    p_agent.add_argument("--mcp-config", help="Override target MCP config file path when using --apply")
    p_agent.add_argument("--dest", help="Target directory for skill install or zip export")
    p_agent.add_argument("--profile", help="Pin custom profile.json path in MCP snippet")
    p_agent.add_argument("--output-dir", help="Pin custom output directory in MCP snippet")
    p_agent.set_defaults(func=_cmd_setup_agent)

    p_doc = sub.add_parser("doctor", help="Check Python, Vault, Templates, LaTeX PDF compiler, and optional BYOK")
    p_doc.add_argument("--profile", help="Custom profile.json path")
    p_doc.set_defaults(func=_cmd_doctor)

    p_ver = sub.add_parser("version", help="Show the installed version (and optionally check PyPI for updates)")
    p_ver.add_argument("--check", action="store_true", help="Compare with the latest release on PyPI (needs network)")
    p_ver.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    p_ver.set_defaults(func=_cmd_version)

    p_help = sub.add_parser("help", help="Show help for PushRank or for one command")
    p_help.add_argument("topic", nargs="?", metavar="<command>", help="Command to describe, e.g. build")
    p_help.set_defaults(func=_cmd_help)

    p_comp = sub.add_parser("completion", help="Print a bash or zsh tab-completion script")
    p_comp.add_argument("shell", choices=("bash", "zsh"))
    p_comp.set_defaults(func=_cmd_completion)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    argv = list(sys.argv[1:] if argv is None else argv)

    if not argv:
        parser.print_help()
        return 0

    first = argv[0]
    commands = _subcommands(parser)
    if not first.startswith("-") and first not in commands:
        print(
            f"pushrank: unknown command '{first}'.{_suggest(first, commands)}\n"
            "Run 'pushrank help' to see all commands.",
            file=sys.stderr,
        )
        return 2

    args = parser.parse_args(argv)
    if getattr(args, "func", None) is None:
        parser.print_help()
        return 0
    try:
        return int(args.func(args))
    except SchemaError as exc:
        print(json.dumps({"error": exc.to_dict()}, indent=2, ensure_ascii=False), file=sys.stderr)
        return 2
    except Exception as exc:
        print(
            json.dumps({"error": {"code": "runtime_error", "message": str(exc)}}, indent=2),
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
