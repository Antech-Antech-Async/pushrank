"""Comprehensive tests for PushRank v0.2: adversarial audit probes, gap matching, LaTeX/PDF build, MCP, Skill Kit, and CLI."""

from __future__ import annotations

import json
import zipfile
from datetime import date
from pathlib import Path

from pushrank.auditor import audit_resume_spec
from pushrank.byok import ByokConfig, propose_resume_spec_via_byok
from pushrank.cli import main as cli_main
from pushrank.latex import (
    build_resume_artifacts,
    detect_pdf_compiler,
    latex_escape,
    render_latex,
)
from pushrank.matcher import analyze_job_gap, detect_tools_in_text
from pushrank.mcp_server import PushRankMcpServer
from pushrank.schema import (
    ResumeSpec,
    SelectedRoleBlock,
    TailoredBullet,
    parse_profile,
    parse_resume_spec,
)
from pushrank.skill_kit import (
    install_mcp_config_codex_toml,
    install_mcp_config_json,
    package_skill_zips,
)
from pushrank.vault import (
    add_confirmed_evidence,
    build_synthetic_sample_profile,
    sanitize_profile_for_llm,
)

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def _sample_profile():
    return parse_profile(build_synthetic_sample_profile())


def _sample_spec() -> ResumeSpec:
    return parse_resume_spec(json.loads((EXAMPLES_DIR / "sample_spec.json").read_text(encoding="utf-8")))


# --- 1. Adversarial Audit Gate Tests (Fixing all v0.1.0b1 Probes!) ---


def test_probe1_honest_indonesian_to_english_non_tech_translation_passes():
    """Probe 1 fix: valid ID->EN translation in Finance must NOT be falsely blocked."""
    raw = build_synthetic_sample_profile()
    raw["experience"] = [
        {
            "id": "exp-fin",
            "organization": "PT Maju Finansial (Synthetic)",
            "role": "Finance Staff",
            "period": "2023 -- Present",
            "evidence": [
                {
                    "id": "ev-fin-1",
                    "text": "Menyusun laporan keuangan bulanan, rekonsiliasi pajak, dan analisis arus kas untuk cabang Surabaya.",
                    "confirmed": True,
                }
            ],
        }
    ]
    profile = parse_profile(raw)
    spec = ResumeSpec(
        target_role="Finance Analyst",
        experience=[
            SelectedRoleBlock(
                entry_id="exp-fin",
                bullets=[
                    TailoredBullet(
                        text="Prepared monthly financial reports, tax reconciliations, and cash flow analysis for the Surabaya branch.",
                        evidence_ids=["ev-fin-1"],
                    )
                ],
            )
        ],
    )
    report = audit_resume_spec(profile, spec)
    assert report.passed is True, report.to_dict()
    assert len(report.provenance) == 1


def test_probe2_invented_tools_and_orchestrated_escalation_blocked():
    """Probe 2 fix: hallucinated AWS/Kubernetes + 'Orchestrated' MUST be hard-blocked."""
    profile = _sample_profile()
    spec = ResumeSpec(
        target_role="Backend Engineer",
        experience=[
            SelectedRoleBlock(
                entry_id="exp-1",
                bullets=[
                    TailoredBullet(
                        text="Orchestrated Python FastAPI payment services on AWS Kubernetes with pytest for 12 endpoints.",
                        evidence_ids=["exp-1-ev-2", "exp-1-ev-3"],
                    )
                ],
            )
        ],
    )
    report = audit_resume_spec(profile, spec)
    assert report.passed is False
    codes = {e.code for e in report.errors}
    assert "ungrounded_tool" in codes
    assert "role_escalation_from_supportive" in codes


def test_scope_to_outcome_escalation_blocked():
    """'served 500K monthly transactions' must NOT be escalated to 'grew transactions to 500K'."""
    profile = _sample_profile()
    spec = ResumeSpec(
        target_role="Backend Engineer",
        experience=[
            SelectedRoleBlock(
                entry_id="exp-1",
                bullets=[
                    TailoredBullet(
                        text="Grew Python FastAPI payment API services to 500K monthly transactions.",
                        evidence_ids=["exp-1-ev-1"],
                    )
                ],
            )
        ],
    )
    report = audit_resume_spec(profile, spec)
    assert report.passed is False
    assert any(e.code == "scope_to_outcome_escalation" for e in report.errors)


def test_prototype_project_commercial_launch_blocked():
    """Prototype project cannot claim commercial/production launch."""
    profile = _sample_profile()
    spec = ResumeSpec(
        target_role="Backend Engineer",
        projects=[
            SelectedRoleBlock(
                entry_id="proj-1",
                bullets=[
                    TailoredBullet(
                        text="Launched commercially a Python SQLite reconciliation tool validating 10,000 rows in under 2 seconds.",
                        evidence_ids=["proj-1-ev-1"],
                    )
                ],
            )
        ],
    )
    report = audit_resume_spec(profile, spec)
    assert report.passed is False
    assert any(e.code == "project_status_escalation" for e in report.errors)


def test_exclusion_lock_and_placeholder_lock_and_expiry_warning():
    raw = build_synthetic_sample_profile()
    raw["credentials"][0]["expires"] = "2024-01"
    profile = parse_profile(raw)
    spec = ResumeSpec(
        target_role="Backend Engineer",
        summary="Built Legacy Campus Static Site and [TBD] modules.",
        experience=[
            SelectedRoleBlock(
                entry_id="exp-1",
                bullets=[
                    TailoredBullet(
                        text="Maintained Python FastAPI payment APIs serving 500K monthly transactions.",
                        evidence_ids=["exp-1-ev-1"],
                    )
                ],
            )
        ],
        credential_ids=["cred-1"],
    )
    report = audit_resume_spec(profile, spec, today=date(2026, 12, 19))
    assert report.passed is False
    err_codes = {e.code for e in report.errors}
    warn_codes = {w.code for w in report.warnings}
    assert "excluded_item_used" in err_codes
    assert "placeholder_detected" in err_codes
    assert "expired_credential" in warn_codes


# --- 2. Matcher & Gap Analyzer Tests (Fixing Probe 4 'go-to-market' bug!) ---


def test_probe4_go_to_market_does_not_trigger_golang():
    jd = (
        "Product Marketing Manager\n"
        "- Plan go-to-market campaigns for B2B SaaS launches\n"
        "- We go through weekly customer interviews\n"
    )
    tools = detect_tools_in_text(jd)
    assert "golang" not in tools
    assert "go" not in tools


def test_three_tier_gap_analysis_direct_transferable_gap():
    profile = _sample_profile()
    jd = (EXAMPLES_DIR / "sample_jd.txt").read_text(encoding="utf-8")
    gap = analyze_job_gap(profile, jd)
    assert "kubernetes" in gap["missing_tools"]
    assert "aws" in gap["missing_tools"]
    assert "golang" not in gap["detected_tools"]
    assert gap["summary"]["direct"] >= 2
    assert gap["summary"]["gap"] >= 1
    assert len(gap["clarification_questions"]) >= 1


# --- 3. LaTeX Escaping, Multi-Template Rendering & Real Local PDF Compilation ---


def test_latex_escaping_handles_nasty_resume_chars():
    escaped = latex_escape("C++ & C# saved $1.2M (30%) in R&D node_modules ~100^2")
    assert r"\&" in escaped
    assert r"\#" in escaped
    assert r"\$1.2M" in escaped
    assert r"30\%" in escaped
    assert r"node\_modules" in escaped


def test_all_three_templates_render_and_compile_if_tex_installed(tmp_path: Path):
    profile = _sample_profile()
    base_spec = _sample_spec()
    compiler = detect_pdf_compiler()

    for tpl in ("harvard", "mit", "general"):
        spec_dict = base_spec.to_dict()
        spec_dict["template"] = tpl
        spec_dict["target_pages"] = 2 if tpl == "general" else 1
        spec = parse_resume_spec(spec_dict)

        tex = render_latex(profile, spec)
        assert "Nadia Kusuma" in tex
        assert "PT Pembayaran Contoh" in tex  # Identity Lock from Vault!
        assert "Aug 2023 -- Present" in tex

        res = build_resume_artifacts(profile, spec, tmp_path / f"cv_{tpl}", compile_pdf=True)
        assert res.ok is True, res.to_dict()
        assert Path(res.tex_path).is_file()
        assert Path(res.audit_report_path).is_file()
        if compiler["available"]:
            assert res.qa["pdf_compiled"] is True, res.qa
            assert res.pdf_path and Path(res.pdf_path).is_file()
            assert res.qa["page_count"] >= 1
            assert "layout_qa" in res.qa
            if res.qa.get("ats_text_ok") is not None:
                assert res.qa["ats_text_ok"] is True
            if res.qa.get("preview_images"):
                assert Path(res.qa["preview_images"][0]).is_file()


# --- 4. MCP Server End-to-End Flow (Zero BYOK Needed!) ---


def test_mcp_server_end_to_end_confirmation_and_build(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    profile_path = tmp_path / "profile.json"
    profile_path.write_text(
        json.dumps(build_synthetic_sample_profile(), indent=2), encoding="utf-8"
    )
    out_dir = tmp_path / "out"
    srv = PushRankMcpServer(profile_path=profile_path, output_dir=out_dir)

    init_resp = srv.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_resp["result"]["serverInfo"]["name"] == "pushrank"

    tools_resp = srv.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
    assert tool_names == {
        "init_profile",
        "get_profile",
        "analyze_job_gap",
        "save_evidence",
        "audit_draft",
        "build_resume",
        "list_applications",
    }

    prompt_resp = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "prompts/get",
            "params": {"name": "tailor_cv", "arguments": {"job_description": "Build Python FastAPI APIs"}},
        }
    )
    assert "analyze_job_gap" in prompt_resp["result"]["messages"][0]["content"]["text"]

    # save_evidence MUST reject if user_confirmed is false
    reject_resp = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "save_evidence",
                "arguments": {"user_confirmed": False, "section": "experience", "entry_id": "exp-1", "text": "Unconfirmed"},
            },
        }
    )
    assert reject_resp["result"]["isError"] is True

    # save_evidence succeeds when user_confirmed is true
    save_resp = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "save_evidence",
                "arguments": {
                    "user_confirmed": True,
                    "section": "experience",
                    "entry_id": "exp-1",
                    "text": "Documented partner API integration guides for 4 external fintech partners.",
                },
            },
        }
    )
    assert save_resp["result"]["isError"] is False

    # build_resume produces .tex + _audit.md (+ .pdf if TeX present)
    build_resp = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {
                "name": "build_resume",
                "arguments": {
                    "spec": _sample_spec().to_dict(),
                    "output_name": "cv_global_payments",
                    "compile_pdf": False,
                },
            },
        }
    )
    assert build_resp["result"]["isError"] is False
    payload = json.loads(build_resp["result"]["content"][0]["text"])
    assert payload["ok"] is True
    assert Path(payload["tex_path"]).is_file()
    assert Path(payload["tex_path"]).parent.name == "cv_global_payments"

    # Custom .tex template file path works in build_resume MCP tool
    custom_tex = tmp_path / "my_custom.tex"
    custom_tex.write_text(
        r"\documentclass[__PAPER__,10pt]{article}" "\n"
        r"\begin{document}" "\n"
        r"{\LARGE __FULL_NAME__}" "\n"
        r"__BODY__" "\n"
        r"\end{document}" "\n",
        encoding="utf-8",
    )
    custom_resp = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 8,
            "method": "tools/call",
            "params": {
                "name": "build_resume",
                "arguments": {
                    "spec": _sample_spec().to_dict(),
                    "output_name": "cv_custom_tpl",
                    "custom_template_path": str(custom_tex),
                    "compile_pdf": False,
                },
            },
        }
    )
    assert custom_resp["result"]["isError"] is False
    custom_payload = json.loads(custom_resp["result"]["content"][0]["text"])
    assert "Nadia Kusuma" in Path(custom_payload["tex_path"]).read_text(encoding="utf-8")

    # Rejects unsafe output_dir outside $HOME
    unsafe_resp = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {
                "name": "build_resume",
                "arguments": {
                    "spec": _sample_spec().to_dict(),
                    "output_name": "cv_bad",
                    "output_dir": "/etc",
                    "compile_pdf": False,
                },
            },
        }
    )
    assert unsafe_resp["result"]["isError"] is True


# --- 5. Vault Persistence, BYOK PII Sanitization, Skill Packager & CLI ---


def test_byok_strips_contact_pii_and_parses_spec():
    profile = _sample_profile()
    sanitized = sanitize_profile_for_llm(profile)
    blob = json.dumps(sanitized)
    assert "nadia.kusuma@example.com" not in blob
    assert "+62-812-0000-0000" not in blob
    assert "Nadia Kusuma" not in blob

    captured = {}

    def fake_transport(url, headers, body, timeout):
        captured["body"] = body
        return {"choices": [{"message": {"content": json.dumps(_sample_spec().to_dict())}}]}

    spec, meta = propose_resume_spec_via_byok(
        profile,
        "Build Python FastAPI APIs",
        {"summary": {}},
        config=ByokConfig(provider="openrouter", endpoint_url="https://openrouter.ai/api/v1/chat/completions", model="test-model"),
        transport=fake_transport,
    )
    assert "nadia.kusuma@example.com" not in json.dumps(captured["body"])
    assert spec.target_role == "Backend Engineer"
    assert meta["provider"] == "openrouter"


def test_skill_kit_zip_packaging_and_cli_roundtrip(tmp_path: Path):
    zips = package_skill_zips(tmp_path / "dist")
    with zipfile.ZipFile(zips["codex_zip"]) as zf:
        assert "pushrank-career-agent/SKILL.md" in zf.namelist()
    with zipfile.ZipFile(zips["claude_zip"]) as zf:
        assert "pushrank-career-agent/Skill.md" in zf.namelist()

    prof_path = tmp_path / "vault.json"
    assert cli_main(["init", "--sample", "--profile", str(prof_path)]) == 0
    assert cli_main(["profile", "--profile", str(prof_path)]) == 0
    assert cli_main(["audit", "--profile", str(prof_path), "--spec", str(EXAMPLES_DIR / "sample_spec.json")]) == 0
    assert (
        cli_main(
            [
                "build",
                "--profile",
                str(prof_path),
                "--spec",
                str(EXAMPLES_DIR / "sample_spec.json"),
                "--template",
                "mit",
                "--out",
                str(tmp_path / "cv_cli_mit"),
                "--no-pdf",
            ]
        )
        == 0
    )
    assert (tmp_path / "cv_cli_mit.tex").is_file()

    saved = add_confirmed_evidence(
        prof_path,
        section="projects",
        entry_id=None,
        project_name="CLI Helper",
        text="Built local JSON validator.",
    )
    assert saved["saved"] is True


def test_mcp_init_profile_and_auto_register_configs(tmp_path: Path):
    fresh_vault = tmp_path / "new_vault.json"
    srv = PushRankMcpServer(profile_path=fresh_vault, output_dir=tmp_path / "out")

    # Rejects without user_confirmed=true
    r1 = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {
                "name": "init_profile",
                "arguments": {"user_confirmed": False, "profile": build_synthetic_sample_profile()},
            },
        }
    )
    assert r1["result"]["isError"] is True

    # Succeeds with user_confirmed=true
    r2 = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {
                "name": "init_profile",
                "arguments": {"user_confirmed": True, "profile": build_synthetic_sample_profile()},
            },
        }
    )
    assert r2["result"]["isError"] is False
    assert fresh_vault.is_file()

    # Refuses accidental overwrite when overwrite=false
    r3 = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 12,
            "method": "tools/call",
            "params": {
                "name": "init_profile",
                "arguments": {"user_confirmed": True, "profile": build_synthetic_sample_profile()},
            },
        }
    )
    assert r3["result"]["isError"] is True

    # Safe merge into JSON MCP config preserves existing servers
    claude_cfg = tmp_path / "claude_desktop_config.json"
    claude_cfg.write_text(json.dumps({"mcpServers": {"other": {"command": "echo"}}}), encoding="utf-8")
    install_mcp_config_json(claude_cfg)
    merged = json.loads(claude_cfg.read_text(encoding="utf-8"))
    assert "other" in merged["mcpServers"]
    assert "pushrank" in merged["mcpServers"]

    # Safe merge into Codex TOML preserves existing sections
    codex_cfg = tmp_path / "config.toml"
    codex_cfg.write_text("[mcp_servers.other]\ncommand = \"echo\"\n", encoding="utf-8")
    install_mcp_config_codex_toml(codex_cfg)
    toml_text = codex_cfg.read_text(encoding="utf-8")
    assert "[mcp_servers.other]" in toml_text
    assert "[mcp_servers.pushrank]" in toml_text


# --- 6. v0.3 Methodology Upgrades: Cross-Domain Entities, Context Metrics, Prestige Guard, Lint & Ledger ---


def test_v03_cross_domain_standard_and_acronym_guard():
    raw = build_synthetic_sample_profile()
    raw["experience"] = [
        {
            "id": "exp-mfg",
            "organization": "PT Pangan Contoh",
            "role": "Project Coordinator",
            "period": "2024 -- Present",
            "evidence": [
                {
                    "id": "ev-mfg-1",
                    "text": "Membantu dokumentasi prosedur operasional standar dan pengujian kualitas pada 4 lini pengemasan sesuai panduan Good Manufacturing Practice.",
                    "confirmed": True,
                }
            ],
        }
    ]
    profile = parse_profile(raw)

    # Honest bilingual acronym usage (SOP, QA, GMP) must PASS
    honest_spec = ResumeSpec(
        target_role="Project Engineer",
        experience=[
            SelectedRoleBlock(
                entry_id="exp-mfg",
                bullets=[
                    TailoredBullet(
                        text="Supported SOP documentation and QA checks across 4 packaging lines aligned with GMP.",
                        evidence_ids=["ev-mfg-1"],
                    )
                ],
            )
        ],
    )
    honest_rep = audit_resume_spec(profile, honest_spec)
    assert honest_rep.passed is True, honest_rep.to_dict()

    # Fabricated non-tech standards/entities (ISO 9001, PLC, SCADA, Six Sigma) must BLOCK
    bad_spec = ResumeSpec(
        target_role="Project Engineer",
        experience=[
            SelectedRoleBlock(
                entry_id="exp-mfg",
                bullets=[
                    TailoredBullet(
                        text="Supported 4 packaging lines with PLC, SCADA, Six Sigma, and ISO 9001 audits.",
                        evidence_ids=["ev-mfg-1"],
                    )
                ],
            )
        ],
    )
    bad_rep = audit_resume_spec(profile, bad_spec)
    assert bad_rep.passed is False
    codes = {e.code for e in bad_rep.errors}
    assert "ungrounded_domain_entity" in codes
    assert len([e for e in bad_rep.errors if e.code == "ungrounded_domain_entity"]) >= 4


def test_v03_metric_context_mismatch_and_prestige_guards():
    profile = _sample_profile()
    # 12 unit tests -> 12 microservices must BLOCK via metric_context_mismatch
    swap_spec = ResumeSpec(
        target_role="Backend Engineer",
        experience=[
            SelectedRoleBlock(
                entry_id="exp-1",
                bullets=[
                    TailoredBullet(
                        text="Built 12 microservices using pytest for payment endpoints.",
                        evidence_ids=["exp-1-ev-3"],
                    )
                ],
            )
        ],
    )
    swap_rep = audit_resume_spec(profile, swap_spec)
    assert swap_rep.passed is False
    assert any(e.code == "metric_context_mismatch" for e in swap_rep.errors)

    # Internal service -> Fortune 500 banking clients / customer-facing must BLOCK
    prestige_spec = ResumeSpec(
        target_role="Backend Engineer",
        experience=[
            SelectedRoleBlock(
                entry_id="exp-2",
                bullets=[
                    TailoredBullet(
                        text="Containerized customer-facing Docker services for Fortune 500 banking clients.",
                        evidence_ids=["exp-2-ev-1"],
                    )
                ],
            )
        ],
    )
    prestige_rep = audit_resume_spec(profile, prestige_spec)
    assert prestige_rep.passed is False
    assert any(e.code == "ungrounded_claim_qualifier" for e in prestige_rep.errors)


def test_v03_hireability_lint_warnings_do_not_block_grounded_claims():
    profile = _sample_profile()
    spec = ResumeSpec(
        target_role="Backend Engineer",
        experience=[
            SelectedRoleBlock(
                entry_id="exp-1",
                bullets=[
                    TailoredBullet(
                        text="Responsible for maintaining Python FastAPI payment APIs serving 500K monthly transactions.",
                        evidence_ids=["exp-1-ev-1"],
                    ),
                    TailoredBullet(
                        text="Supported PostgreSQL.",
                        evidence_ids=["exp-1-ev-2"],
                    ),
                ],
            )
        ],
    )
    rep = audit_resume_spec(profile, spec)
    assert rep.passed is True, rep.to_dict()
    warn_codes = {w.code for w in rep.warnings}
    assert "weak_opening_cliche" in warn_codes
    assert "bullet_too_short" in warn_codes


def test_v03_application_ledger_cli_history_and_mcp_list(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    profile_path = tmp_path / "profile.json"
    profile_path.write_text(
        json.dumps(build_synthetic_sample_profile(), indent=2), encoding="utf-8"
    )
    out_dir = tmp_path / "out"
    srv = PushRankMcpServer(profile_path=profile_path, output_dir=out_dir)

    build_resp = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 20,
            "method": "tools/call",
            "params": {
                "name": "build_resume",
                "arguments": {
                    "spec": _sample_spec().to_dict(),
                    "output_name": "cv_ledger_test",
                    "compile_pdf": False,
                },
            },
        }
    )
    assert build_resp["result"]["isError"] is False
    bpayload = json.loads(build_resp["result"]["content"][0]["text"])
    assert bpayload["application_id"]
    assert Path(bpayload["spec_snapshot_path"]).is_file()

    list_resp = srv.handle_message(
        {
            "jsonrpc": "2.0",
            "id": 21,
            "method": "tools/call",
            "params": {
                "name": "list_applications",
                "arguments": {"company": "Global Payments", "limit": 5},
            },
        }
    )
    assert list_resp["result"]["isError"] is False
    lpayload = json.loads(list_resp["result"]["content"][0]["text"])
    assert lpayload["count"] == 1
    app = lpayload["applications"][0]
    assert app["target_company"] == "Global Payments Example"
    assert "exp-1-ev-1" in app["evidence_ids_used"]
    assert len(app["spec_sha256"]) == 64

    # CLI `pushrank history` reads the exact same ledger
    assert cli_main(["history", "--company", "Global", "--ledger", str(srv.ledger_path)]) == 0


def test_v03_cross_domain_methodology_benchmark_regression():
    import importlib.util

    bench_file = Path(__file__).resolve().parent.parent / "benchmarks" / "eval_methodology.py"
    spec_mod = importlib.util.spec_from_file_location("eval_methodology", bench_file)
    assert spec_mod and spec_mod.loader
    mod = importlib.util.module_from_spec(spec_mod)
    spec_mod.loader.exec_module(mod)
    res = mod.run_benchmark()
    v03 = res["regimes"]["v03_8lock_domain_agnostic"]
    assert v03["false_positive_rate"] == 0.0
    assert v03["precision"] == 1.0
    assert v03["recall"] == 1.0
    assert v03["f1"] == 1.0
    # Explicitly verify semantic boundary honesty (not falsely over-claiming)
    assert v03["semantic_boundary_total"] == 4


def test_cli_general_commands(capsys, monkeypatch):
    import pytest

    from pushrank import __version__
    from pushrank import cli as cli_mod

    # No arguments: help, not an argparse error
    assert cli_main([]) == 0
    assert "<command>" in capsys.readouterr().out

    # --version / -V exit via argparse with code 0
    for flag in ("--version", "-V"):
        with pytest.raises(SystemExit) as exc:
            cli_main([flag])
        assert exc.value.code == 0
        assert f"pushrank {__version__}" in capsys.readouterr().out

    assert cli_main(["version"]) == 0
    assert capsys.readouterr().out.startswith(f"pushrank {__version__}")

    # help <command> and typo suggestions
    assert cli_main(["help", "build"]) == 0
    assert "--spec" in capsys.readouterr().out
    assert cli_main(["help", "biuld"]) == 2
    assert "Did you mean 'build'?" in capsys.readouterr().err
    assert cli_main(["biuld"]) == 2
    assert "Did you mean 'build'?" in capsys.readouterr().err

    # version --check without touching the network
    monkeypatch.setattr(cli_mod, "_latest_pypi_version", lambda timeout=5.0: "99.0.0")
    assert cli_main(["version", "--check", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["latest"] == "99.0.0" and report["update_available"] is True

    def offline(timeout=5.0):
        raise OSError("offline")

    monkeypatch.setattr(cli_mod, "_latest_pypi_version", offline)
    assert cli_main(["version", "--check"]) == 1
    assert "Could not reach PyPI" in capsys.readouterr().err

    # completion scripts list every command
    assert cli_main(["completion", "bash"]) == 0
    script = capsys.readouterr().out
    assert "complete -o default -F _pushrank pushrank" in script
    for name in ("build", "doctor", "version", "help", "completion"):
        assert f"{name})" in script


def test_cli_version_ordering():
    from pushrank.cli import _parse_version

    ordered = ["0.2.0a1", "0.2.0a2", "0.2.0b1", "0.2.0rc1", "0.2.0", "0.2.1", "0.10.0", "1.0"]
    assert sorted(ordered, key=_parse_version) == ordered
