# Contributing to PushRank

PushRank is an open-source, agent-native CV tailoring engine (`Apache-2.0`). Contributions that strengthen deterministic truth guarantees, template craftsmanship, or AI agent ergonomics are welcome.

## High-Impact Contribution Areas

1. **LaTeX CV Templates (`src/pushrank/latex.py` or `~/.pushrank/templates/`):**
   - Must compile cleanly with `pdflatex` / `latexmk` using standard TeX Live packages (`lmodern`, `T1`, `glyphtounicode`).
   - Zero `--shell-escape`, zero external icon/image dependencies, and verified ATS text extractability via `pdftotext`.
   - Include a regression test verifying compilation with special characters (`C++`, `C#`, `30%`, `R&D`, `$1.2M`, `node_modules`).
2. **Deterministic Audit Guardrails (`src/pushrank/auditor.py`):**
   - Multi-language role-escalation & scope-vs-outcome rules (Indonesian, English, and more) with both positive (must block) and negative (must NOT falsely block honest translations) test cases.
3. **AI Agent Ecosystem Integrations (`src/pushrank/skill_kit.py`, `mcp_server.py`):**
   - Smooth setup targets for Claude Desktop, Claude Code, Codex, Cursor, Windsurf, OpenCode, and T3 Code.

## Privacy Rule (Mandatory)
- **Never commit real personal CVs, phone numbers, emails, or API keys.** All examples and tests must use 100% synthetic data (`@example.com`, fictional companies).

## Running Tests Locally
```bash
PYTHONPATH=src pytest tests/ -v
ruff check src tests _build_backend.py
```

## Releasing (maintainers)

See [RELEASING.md](RELEASING.md) for how versions are bumped and published to PyPI.
