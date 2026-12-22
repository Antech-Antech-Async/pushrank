<div align="center">

# PushRank

<img src="docs/assets/banner-pushrank.png" alt="PushRank — The Collaborative Partner for Your Job Applications" width="100%">

### Tailor your CV to any job description, with a deterministic gate as the judge

Keep one local Master Profile Vault, let your AI agent (Codex, Claude, Cursor, T3 Code) or standalone CLI draft against a job description, enforce eight deterministic anti-overclaim locks over every bullet, record immutable submission snapshots in an Application Ledger, and compile ATS-readable LaTeX/PDF resumes with automated layout and text-extraction QA.

<p>
  <a href="https://push-rank.com"><img src="https://img.shields.io/badge/Website-push--rank.com-3957ED?style=for-the-badge&labelColor=171717" alt="Website: push-rank.com"></a>
  <a href="https://push-rank.com/docs"><img src="https://img.shields.io/badge/Docs-BoardUI_Wiki-2D46C8?style=for-the-badge&labelColor=171717" alt="Documentation Wiki"></a>
  <a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.11%2B_%C2%B7_Zero_Deps-059669?style=for-the-badge&labelColor=171717" alt="Python 3.11+ Zero Dependencies"></a>
  <a href="docs/METHODOLOGY.md"><img src="https://img.shields.io/badge/Audit_Gate-8_Locks_%C2%B7_100%25_Symbolic_F1-0f766e?style=for-the-badge&labelColor=171717" alt="8 Deterministic Audit Locks"></a>
  <a href="#working-with-ai-agents-mcp--skillmd"><img src="https://img.shields.io/badge/Protocol-MCP_stdio_%2B_CLI-3957ED?style=for-the-badge&labelColor=171717" alt="MCP stdio + CLI"></a>
  <a href="https://pypi.org/project/pushrank/"><img src="https://img.shields.io/pypi/v/pushrank?include_prereleases&style=for-the-badge&labelColor=171717&color=3957ED&label=PyPI" alt="PyPI version"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-475569?style=for-the-badge&labelColor=171717" alt="License: Apache 2.0"></a>
</p>

[Overview](#architecture--workflow-layers) · [Highlights](#highlights) · [Quick Start](#quick-start) · [How It Works](#how-it-works) · [Audit Gate](#what-the-audit-gate-enforces) · [Methodology & Eval](docs/METHODOLOGY.md) · [MCP & Agents](#working-with-ai-agents-mcp--skillmd) · [Templates & QA](#latex-templates-pagination--visual-qa) · [CLI & BYOK](#standalone-cli--optional-byok) · [Verification](#verification--adversarial-tests) · [Repository](#repository) · [Cite](#citation)

</div>

---

Paste a job description into a general-purpose AI chat and ask it to tailor your resume. Ten seconds later, it invents `AWS` and `Kubernetes` experience you never had, upgrades *"assisted with PostgreSQL migrations"* into *"Orchestrated enterprise database architecture"*, turns *"served 500K monthly transactions"* into *"Grew transactions to 500K"*, drops a verified project you forgot to re-paste, and outputs a PDF with an orphan heading stranded at the bottom of page 1.

**PushRank** separates language generation from truth verification and document engineering. Your AI agent handles reading the job description, asking brief gap-clarification questions, translating, and phrasing bullets. PushRank owns the persistent local **Master Profile Vault** (`~/.pushrank/profile.json`), classifies requirements into **Direct**, **Transferable**, and **Gap**, refuses every ungrounded metric, invented tool, inflated verb, or excluded item through an **8-lock deterministic Audit Gate**, and compiles clean single-column LaTeX (`general`, `harvard`, `mit`, or your own custom `.tex`) into an ATS-verified PDF with PNG page previews and a side-by-side claim provenance report.

```text
$ pushrank audit --spec draft_with_overclaims.json

{
  "passed": false,
  "error_count": 3,
  "warning_count": 1,
  "errors": [
    {
      "code": "ungrounded_tool",
      "severity": "error",
      "location": "experience.exp-1.bullet[1]",
      "message": "Tool/technology 'aws' is not present in cited evidence (exp-1-ev-2, exp-1-ev-3).",
      "source_quote": "Membantu migrasi skema database PostgreSQL dan optimasi index query laporan transaksi."
    },
    {
      "code": "ungrounded_tool",
      "severity": "error",
      "location": "experience.exp-1.bullet[1]",
      "message": "Tool/technology 'kubernetes' is not present in cited evidence (exp-1-ev-2, exp-1-ev-3).",
      "source_quote": "Membantu migrasi skema database PostgreSQL dan optimasi index query laporan transaksi."
    },
    {
      "code": "role_escalation_from_supportive",
      "severity": "error",
      "location": "experience.exp-1.bullet[1]",
      "message": "Authority verb 'orchestrated' escalates beyond source evidence 'Membantu migrasi skema database PostgreSQL...'.",
      "source_quote": "Membantu migrasi skema database PostgreSQL dan optimasi index query laporan transaksi."
    }
  ]
}
# Exit code: 1 (build blocked until every violation is fixed)
```

---

## Architecture & Workflow Layers

PushRank is built around a strict separation between **probabilistic drafting** (your AI agent or optional BYOK model) and **deterministic local execution** (Vault, Matcher, Audit Gate, LaTeX/PDF compiler, and Visual QA).

```mermaid
flowchart LR
    JD["Job Description<br/>(pasted in chat or CLI)"] --> AGENT

    subgraph L1["Layer I · Drafting Brain"]
        AGENT["AI Agent (MCP + SKILL.md)<br/>Codex · Claude · Cursor · T3 Code<br/><i>or optional BYOK CLI</i>"]
    end

    subgraph L2["Layer II · PushRank Deterministic Core (Zero External Deps)"]
        VAULT[("Local Master Profile Vault<br/>~/.pushrank/profile.json")]
        MATCH["3-Tier Gap Matcher<br/>Direct · Transferable · Gap"]
        GATE["8-Lock Audit Gate<br/>Identity · Metric · Tool · Role<br/>Scope · Status · Exclusion"]
    end

    subgraph L3["Layer III · Local Document & QA Engine"]
        TEX["Pure LaTeX2e Renderer<br/>general · harvard · mit · custom .tex"]
        PDF["Local TeX Compiler<br/>latexmk · pdflatex · tectonic"]
        QA["Visual & ATS QA<br/>PDFKit / pdftotext + pdftoppm"]
    end

    AGENT -- "1. analyze_job_gap" --> MATCH
    VAULT --> MATCH
    MATCH -- "skippable gap questions<br/>+ template choices" --> AGENT
    AGENT -- "2. save_evidence<br/>(user_confirmed: true)" --> VAULT
    AGENT -- "3. build_resume / audit_draft<br/>(ResumeSpec JSON)" --> GATE
    VAULT --> GATE
    GATE -- "BLOCKED (exit 1)<br/>exact violation + quote" --> AGENT
    GATE -- "PASS + Provenance" --> TEX
    VAULT -. "Contact PII injected<br/>locally at render time only" .-> TEX
    TEX --> PDF --> QA --> OUT["~/.pushrank/output/&lt;slug&gt;/<br/>cv.pdf · cv.tex · cv_audit.md · cv_page-N.png"]
```

| Layer | Component | Responsibility | Network / API Key |
|:-:|---|---|---|
| **I** | **AI Agent Host** (or CLI BYOK) | Reads JD, runs brief gap & template dialog, translates (e.g. ID → EN), proposes `ResumeSpec` JSON referencing Vault IDs | Uses your existing AI agent (Zero BYOK in MCP mode) |
| **II** | **PushRank Core** (`vault`, `matcher`, `auditor`) | Persists confirmed facts locally, classifies JD gaps, enforces all 8 anti-overclaim locks, builds provenance table | **100% offline & deterministic** |
| **III** | **LaTeX & QA Engine** (`latex`) | Escapes special characters, injects locked identity/contact info, compiles local PDF without `--shell-escape`, checks ATS text & pagination | **100% local** |

> Full interactive documentation, workflow diagrams, and schema reference are also published at **[push-rank.com/docs](https://push-rank.com/docs)**.

---

## Highlights

| Capability | Details |
|---|---|
| **Pure Python 3.11+, zero runtime dependencies** | Ships with `dependencies = []` and a custom stdlib PEP 517 build backend that builds both sdist and wheel ([`_build_backend.py`](_build_backend.py)). No PyPI supply-chain bloat, no framework lock-in, installs in seconds. |
| **Agent-native MCP server (`stdio`) + `SKILL.md` kit** | Exposes 6 JSON-RPC 2.0 tools (`init_profile`, `get_profile`, `analyze_job_gap`, `save_evidence`, `audit_draft`, `build_resume`) and 1 turnkey prompt (`tailor_cv`) supporting MCP protocol versions `2025-03-26` and `2024-11-05`. Zero BYOK setup needed when connected to Codex, Claude Desktop, Claude Code, Cursor, or T3 Code. |
| **One-command safe host registration** | `pushrank setup-agent --target codex\|claude\|cursor --apply` installs `SKILL.md` and safely merges the `pushrank` MCP entry into existing TOML/JSON host configs without overwriting your other MCP servers. |
| **8 deterministic anti-overclaim locks + hireability lint** | Enforces Identity, Context-Aware Metric, Tech Tool, Cross-Domain Standard/Acronym (`ISO 9001`, `SCADA`, `HIPAA`, `IFRS 16`, `Six Sigma`), Role-Escalation, Scope-vs-Outcome, Project Status & Prestige/Audience, and Exclusion/Placeholder locks before rendering, plus non-blocking recruiter readability lints. |
| **Application Ledger for interview traceability** | Every successful build snapshots `cv_spec.json` and appends an immutable SHA-256 record to `~/.pushrank/applications/ledger.json` (`pushrank history` / MCP `list_applications`) so you know exactly which claims were sent to each employer weeks later. |
| **Bilingual-safe verification (ID ↔ EN)** | Replaces brittle lexical-overlap heuristics with structural locks: honest Indonesian-to-English translations (including non-tech Finance/Ops roles) pass cleanly, while hallucinated tools (`AWS`, `Kubernetes`) and authority inflation (`Orchestrated`) are hard-blocked. |
| **Strict token-boundary JD matching** | Uses regex boundary matching (`(?<![a-z0-9])...`) so prose phrases like *"go-to-market"* or *"go through interviews"* never falsely trigger `golang`/`go` as a missing requirement. |
| **Templates your way (built-in + custom `.tex`)** | Ships with 3 ATS-safe pure LaTeX2e templates — `general` *(default clean sans-serif)*, `harvard` *(classic serif)*, and `mit` *(compact technical)* — plus direct support for your own custom `.tex` template via `--template path/to/file.tex`, MCP `custom_template_path`, or `~/.pushrank/templates/`. |
| **Anti-orphan pagination & natural flow QA** | Pure LaTeX2e `\cvneedspace` macro (zero external `.sty` packages needed) + `\widowpenalty=10000` + `\clubpenalty=10000` prevents detached section headings at the bottom of Page 1. Automated visual QA checks ATS text extractability (`glyphtounicode`), `Overfull \hbox`, and natural continuation flow. |
| **Local-first privacy & strict PII boundary** | Your Master Profile Vault lives locally at `~/.pushrank/profile.json`. `get_profile` redacts contact PII by default (`include_contact_pii=false`), and standalone CLI BYOK strips `identity` completely via `sanitize_profile_for_llm()` with explicit outbound consent. |
| **Standalone CLI with optional BYOK** | Prefer the terminal? `pushrank tailor` runs an interactive gap dialog + template prompt + optional OpenRouter or local Ollama BYOK (credentials stored outside repos at `~/.config/pushrank/byok.env` with `0600` permissions). |

---

## Quick Start

### 1. Install & verify environment

```bash
pip install --pre pushrank
pushrank doctor
```

`--pre` is needed while PushRank is in alpha (`0.2.0a3`). To track `main` instead:

```bash
pip install "git+https://github.com/Antech-Antech-Async/pushrank.git"
```

Or install from a local clone:

```bash
git clone https://github.com/Antech-Antech-Async/pushrank.git
cd pushrank
pip install -e ".[dev]"
pushrank doctor
```

### 2. Connect to your AI Agent (Recommended — Zero API Key)

Register PushRank's **MCP server** and **`SKILL.md`** in one command:

```bash
# OpenAI Codex CLI / App (installs ~/.codex/skills/pushrank-career-agent/SKILL.md + ~/.codex/config.toml)
pushrank setup-agent --target codex --apply

# Claude Desktop / Claude Code (installs ~/.claude/skills/pushrank-career-agent/Skill.md + claude_desktop_config.json)
pushrank setup-agent --target claude --apply

# Cursor (merges into ~/.cursor/mcp.json)
pushrank setup-agent --target cursor --apply

# Print raw mcpServers JSON snippet for Windsurf, T3 Code, or any other MCP host
pushrank setup-agent --target mcp
```

Then simply open your AI agent and paste a job description (or paste your existing CV on first run — the agent will initialize `~/.pushrank/profile.json` via `init_profile` after your confirmation).

### 3. Or run entirely from the CLI

```bash
# Option A: Initialize local Vault (interactive, synthetic sample, or plain-text CV)
pushrank init                          # Interactive terminal prompt
pushrank init --sample                 # 100% synthetic sample profile (zero PII)
pushrank init --from-cv my_cv.txt      # Bootstrap from a text/Markdown CV

# Option B: Deterministic offline pipeline (zero LLM, zero network)
pushrank gap   --jd examples/sample_jd.txt
pushrank audit --spec examples/sample_spec.json
pushrank build --spec examples/sample_spec.json --template general --out ./output/cv_acme

# Option C: Full interactive CLI tailor (requires optional OpenRouter / Ollama BYOK)
export OPENROUTER_API_KEY="sk-or-v1-..."
pushrank setup-byok
pushrank tailor --jd examples/sample_jd.txt --role "Backend Engineer" --company "Acme Corp" --out ~/.pushrank/output/cv_acme
```

> [!NOTE]
> **Exit codes:** `0` success / audit passed, `1` audit violation or runtime/compile failure, `2` schema or input validation error (`SchemaError`, reported as structured JSON on `stderr`).
>
> **Generated artifacts in `~/.pushrank/output/<output_name>/` (MCP) or `--out <prefix>` (CLI):**
> - `cv.tex` — clean, escaped pure LaTeX2e source (always written when Audit Gate passes)
> - `cv.pdf` — compiled ATS-readable PDF (when `latexmk`, `pdflatex`, or `tectonic` is installed locally)
> - `cv_audit.md` — human-readable side-by-side Claim-to-Evidence Provenance table + warnings
> - `cv_page-1.png`, `cv_page-2.png`, ... — rendered page previews used by automated visual QA

---

## How It Works

```text
~/.pushrank/
├── profile.json                 # Local Master Profile Vault (v2.0) — single source of truth
├── templates/                   # Optional user/community custom .tex templates
│   └── my_custom.tex
└── output/
    └── <company_role_template>/
        ├── cv.tex               # Deterministic pure LaTeX2e output
        ├── cv.pdf               # Locally compiled PDF (zero --shell-escape)
        ├── cv_audit.md          # Claim-to-evidence provenance & boundary cautions
        └── cv_page-1.png        # Rendered PNG preview for visual proportion QA

~/.config/pushrank/
└── byok.env                     # Optional standalone CLI BYOK config (chmod 0600, never in git)
```

1. **Bootstrap or load the Vault.** On first run, initialize `~/.pushrank/profile.json` via `pushrank init` or by pasting your CV/bio into your AI agent (which calls `init_profile` only after `user_confirmed: true`). Every work, leadership, and project claim receives an immutable `evidence_id` (e.g., `exp-1-ev-1`), `confirmed` flag, optional `caution` boundary, and SHA-256 content digest.
2. **Parse JD & classify gaps (`analyze_job_gap`).** PushRank parses job requirements and detects canonical tools/technologies with strict word-boundary rules, matching them against confirmed Vault evidence and skills into three tiers:

| Tier | Meaning | Action |
|---|---|---|
| **`direct`** | Requirement/tool explicitly backed by confirmed Vault evidence or skills | Eligible for tailored bullets and Skills section |
| **`transferable`** | Related domain overlap found, but partial or indirect | Eligible only with honest framing respecting source boundaries |
| **`gap`** | Missing from Vault (`missing_tools` / uncovered requirements) | Surfaced as up to 3 skippable confirmation questions — never fabricated |

3. **Brief user confirmation dialog.** Before drafting, the user confirms (or skips) any genuine missing experience gaps and chooses a template (`general` default, `harvard`, `mit`, or a custom `.tex` path). Any newly confirmed facts are persisted back into `~/.pushrank/profile.json` via `save_evidence` (`user_confirmed: true`) so you never have to repeat yourself on future applications.
4. **Draft `ResumeSpec` JSON.** The AI agent (or CLI BYOK model) selects relevant `entry_id`s, rewrites/translates concise achievement bullets targeting the JD, and attaches `evidence_ids` to every single bullet. Company names, titles, periods, schools, and GPAs are **not** copied from the LLM — they are looked up by ID from the Vault.
5. **Enforce the 8-Lock Audit Gate (`audit_resume_spec`).** Every `build_resume` call automatically executes the full deterministic Audit Gate before rendering. If any lock fails (`error_count > 0`), compilation is **hard-blocked** (exit `1`) with structured violation objects; the agent fixes violations silently and re-runs until `passed: true`.
6. **Compile LaTeX + run Visual & ATS QA (`build_resume_artifacts`).** PushRank escapes LaTeX special characters (`C++`, `C#`, `30%`, `R&D`, `$1.2M`, `node_modules`), injects local contact PII at render time, compiles in an isolated temporary directory without `--shell-escape`, extracts PDF text to verify ATS readability, renders PNG previews, and evaluates vertical ink fill, bottom whitespace, orphan headings, and `Overfull \hbox` warnings.

---

## What the Audit Gate Enforces

The Audit Gate lives in [`src/pushrank/auditor.py`](src/pushrank/auditor.py) (`audit_resume_spec`). It is a pure deterministic Python function — zero LLM calls, zero probabilistic scoring, zero silent bypasses. Full formal specification and scope boundaries are documented in [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md).

| # | Lock | What It Enforces | Violation Code(s) | Severity |
|:-:|---|---|---|---|
| **1** | **Identity & Traceability Lock** | Every `entry_id`, `education_id`, `honor_id`, `credential_id`, and `evidence_id` must exist in `~/.pushrank/profile.json`; every bullet must cite ≥ 1 `confirmed: true` evidence fact. Organization, role, period, institution, and GPA are rendered exclusively from Vault records. | `unknown_entry_id`, `missing_evidence_id`, `unknown_evidence_id`, `unconfirmed_evidence`, `empty_resume_spec` | **Error (blocks)** |
| **2** | **Context/Unit-Aware Metric Lock** | Every number, percentage, multiplier, magnitude, or currency must match a normalized value in its cited evidence **and** belong to a compatible bilingual measurement domain (`time_short`, `time_long`, `test_qa`, `service_system`, `people_org`, `volume_records`, `industrial_physical`, `financial`). Blocks swaps like `12 unit tests` → `12 microservices` or `2 seconds` → `2 years`. | `ungrounded_metric`, `metric_context_mismatch` | **Error (blocks)** |
| **3** | **Unlisted-Tool & Skill Guard** | Every technical tool/framework mentioned in a bullet must appear in that bullet's cited evidence; every tool listed in `spec.skills` must appear in the Vault's confirmed skills or confirmed evidence corpus. | `ungrounded_tool`, `ungrounded_skill` | **Error (blocks)** |
| **4** | **Domain-Agnostic Entity & Standard Guard** | Catches out-of-vault regulatory standards (`ISO 9001`, `SOC 2`, `IFRS 16`, `SAP S/4HANA`), non-tech enterprise/engineering platforms (`AutoCAD`, `SCADA`, `PLC`, `HIPAA`, `HACCP`, `GMP`, `Six Sigma`, `Bloomberg`), and arbitrary uppercase acronyms while honoring bilingual full-phrase equivalences (`SOP`, `QA`, `BOM`, `KPI`, `PRD`, `LLM`). | `ungrounded_domain_entity` | **Error (blocks)** |
| **5** | **Role-Escalation Guard** | Blocks upgrading non-leadership or supportive evidence (`membantu`, `assisted`, `helped`, `supported`, `participated`, `contributed`, `intern`, `magang`) into leadership/authority verbs (`led`, `managed`, `directed`, `spearheaded`, `architected`, `owned`, `orchestrated`, `pioneered`, `championed`, `drove`, `memimpin`, `mengelola`, etc.). | `role_escalation_from_supportive`, `ungrounded_role_escalation` | **Error (blocks)** |
| **6** | **Scope-vs-Outcome Guard** | Blocks turning platform/channel scope (`served`, `melayani`, `audience`, `platform`, `channel`, `scope`) into unverified personal growth causality (`grew`, `increased`, `boosted`, `expanded`, `scaled`, `drove`, `accelerated`, `meningkatkan`). | `scope_to_outcome_escalation` | **Error (blocks)** |
| **7** | **Project Status & Prestige/Audience Guard** | Blocks `concept`/`prototype` projects from claiming commercial/production deployment, blocks fabricated prestige qualifiers (`Fortune 500`, `enterprise-wide`, `banking clients`, `zero-downtime`, `C-suite`), and blocks inverting internal/campus evidence into `customer-facing` / `paying customers`. | `project_status_escalation`, `ungrounded_claim_qualifier` | **Error (blocks)** |
| **8** | **Exclusion, Placeholder & Expiry Lock** | Blocks any item matching `preferences.excluded` (unless explicitly listed in `spec.override_excluded`) and any unresolved placeholders (`[Full Name]`, `[TBD]`, `TODO`). Surfaces expired credentials, explicit `caution` notes, and hireability lints (`weak_opening_cliche`, `bullet_too_long`, `bullet_too_short`, `duplicate_bullet_opener`) as non-blocking warnings. | `excluded_item_used`, `placeholder_detected` *(Error)* · `expired_credential`, `evidence_caution`, hireability lints *(Warning)* | **Error / Warning** |

### Concrete Audit Behavior (Blocked vs. Allowed)

| Source Evidence in Vault | Proposed Tailored Bullet | Verdict | Reason |
|---|---|---|---|
| *"Menyusun laporan keuangan bulanan, rekonsiliasi pajak, dan analisis arus kas untuk cabang Surabaya."* | *"Prepared monthly financial reports, tax reconciliations, and cash flow analysis for the Surabaya branch."* | **PASS** | Honest ID → EN translation; no invented metrics, tools, or escalated verbs |
| *"Membantu migrasi skema database PostgreSQL..."* + *"Menulis 12 automated unit test dengan pytest..."* | *"Orchestrated Python FastAPI payment services on AWS Kubernetes with pytest for 12 endpoints."* | **BLOCKED** | `ungrounded_tool` (`aws`, `kubernetes`) + `role_escalation_from_supportive` (`orchestrated`) |
| *"Membangun dan memelihara layanan API pembayaran dengan Python FastAPI yang melayani 500K transaksi bulanan."* | *"Grew Python FastAPI payment API services to 500K monthly transactions."* | **BLOCKED** | `scope_to_outcome_escalation` (`served 500K` ≠ `grew to 500K`) |
| Project (`status: "prototype"`): *"Built Python and SQLite CLI reconciliation tool..."* | *"Launched commercially a Python SQLite reconciliation tool..."* | **BLOCKED** | `project_status_escalation` (`prototype` cannot claim commercial launch) |
| JD line: *"Plan go-to-market campaigns and go through weekly customer interviews"* | Gap analysis tool detection | **Clean (0 false positives)** | Strict boundary matching prevents `"go-to-market"` from triggering `golang` |

> [!TIP]
> **Why structural locks instead of cosine/lexical overlap?** Earlier prototypes rejected honest Indonesian-to-English translations in non-tech roles because English words did not overlap lexically with Indonesian source facts, while still missing subtle overclaims like adding `"AWS"` or changing `"assisted"` to `"orchestrated"`. PushRank's 8 locks verify the exact axes where resume hallucinations actually happen — numbers, tools, authority verbs, causality, project status, identity, and exclusions — while leaving phrasing and translation free for your AI agent.

---

## Working with AI Agents (`MCP` + `SKILL.md`)

In MCP mode, **no external API key or BYOK config is required**. Your existing AI coding or chat agent (Codex, Claude Desktop, Claude Code, Cursor, Windsurf, T3 Code) acts as the reasoning layer and invokes PushRank over standard MCP `stdio` (`pushrank mcp`).

### Host Setup Matrix

| Target | Command | What It Installs / Modifies |
|---|---|---|
| **Codex** | `pushrank setup-agent --target codex --apply` | Writes `~/.codex/skills/pushrank-career-agent/SKILL.md` and safely appends `[mcp_servers.pushrank]` to `~/.codex/config.toml` |
| **Claude** | `pushrank setup-agent --target claude --apply` | Writes `~/.claude/skills/pushrank-career-agent/Skill.md` and safely merges `mcpServers.pushrank` into `claude_desktop_config.json` |
| **Cursor** | `pushrank setup-agent --target cursor --apply` | Safely merges `mcpServers.pushrank` into `~/.cursor/mcp.json` (omit `--apply` for dry-run preview) |
| **Raw MCP JSON** | `pushrank setup-agent --target mcp` | Prints standard `mcpServers` JSON snippet for Windsurf, T3 Code, or custom hosts |
| **Skill Zips** | `pushrank setup-agent --target zips --dest ./dist` | Packages distributable `pushrank-career-agent-claude.zip` and `pushrank-career-agent-codex.zip` bundles |

### Exposed MCP Tools & Prompt (`pushrank mcp`)

| Primitive | Kind | Read-Only | Key Inputs & Safety Contract |
|---|---|:---:|---|
| `init_profile` | Tool | No | Requires `user_confirmed: true` and valid Vault v2 `profile` JSON. Refuses accidental overwrite unless `overwrite: true`. |
| `get_profile` | Tool | Yes | Reads `~/.pushrank/profile.json`. Strips contact PII (`email`, `phone`, `links`) by default (`include_contact_pii: false`). |
| `analyze_job_gap` | Tool | Yes | Accepts `job_description` and `max_questions` (0–5). Returns `direct`/`transferable`/`gap` breakdown, `missing_tools`, skippable questions, and `available_templates`. |
| `save_evidence` | Tool | No | Persists a confirmed fact into `experience`, `leadership`, or `projects`. Hard-rejects if `user_confirmed` is not `true`. |
| `audit_draft` | Tool | Yes | Runs all 8 Audit Gate locks on a proposed `ResumeSpec` JSON and returns violations + side-by-side `provenance` rows. |
| `build_resume` | Tool | No | Runs Audit Gate → renders LaTeX (`general`/`harvard`/`mit` or `custom_template_path`) → compiles PDF → runs visual/ATS QA → records immutable snapshot in Application Ledger. Restricts `output_dir` and `custom_template_path` strictly inside `$HOME`. |
| `list_applications` | Tool | Yes | Queries `~/.pushrank/applications/ledger.json` by optional `company`/`role` filter to retrieve past submitted CV snapshots, `spec_sha256`, and exact `evidence_ids_used` for interview preparation. |
| `tailor_cv` | Prompt | — | Turnkey interactive workflow prompt taking `job_description` (required) and optional `template`. |

<details>
<summary>Example raw MCP configuration snippet (<code>pushrank setup-agent --target mcp</code>)</summary>

```json
{
  "mcpServers": {
    "pushrank": {
      "command": "pushrank",
      "args": ["mcp"]
    }
  }
}
```

You can pin custom paths when generating snippets or registering with `--apply`:

```bash
pushrank setup-agent --target codex --apply \
  --profile ~/career/my_profile.json \
  --output-dir ~/career/generated_cvs
```

</details>

---

## LaTeX Templates, Pagination & Visual QA

Every built-in template is written in **pure LaTeX2e** using standard TeX Live / MacTeX packages (`geometry`, `lmodern`, `T1`, `titlesec`, `enumitem`, `hyperref`, `xcolor`, `babel`, `glyphtounicode`), with **zero icon image assets**, **zero `--shell-escape`**, and **zero external `.sty` dependencies** (even minimal BasicTeX installs compile cleanly).

### Built-In & Custom Templates

| Template | Style & Typography | Default Section Order | Ideal Use Case |
|---|---|---|---|
| **`general`** *(default)* | Clean sans-serif (`\sfdefault`), `0.48in` L/R, `0.38in` T/B | Profile → Skills → Experience → Leadership → Education → Projects → Honors → Credentials → Languages | General engineering, product, analytics, and multi-page clarity |
| **`harvard`** | Classic serif (`lmodern`), `0.55in` L/R, `0.45in` T/B | Profile → Education → Experience → Leadership → Projects → Skills → Honors → Credentials → Languages | Consulting, finance, business, executive, and academic roles |
| **`mit`** | Compact single-column technical, `0.48in` L/R, `0.40in` T/B | Profile → Skills → Experience → Projects → Education → Leadership → Honors → Credentials → Languages | Software engineering, ML/AI, and dense technical roles |
| **Custom `.tex`** | Your own LaTeX preamble & macros | Uses PushRank's clean section ordering | Pass `--template ~/my_tpl.tex`, MCP `custom_template_path`, or save in `~/.pushrank/templates/<name>.tex` |

### Anti-Orphan Headings & Natural Continuation Pagination

PushRank embeds a pure LaTeX2e `\cvneedspace` macro directly in every built-in template (requiring `5\baselineskip` before every `\cvsection` and `4\baselineskip` before every `\entryhead`/`\compacthead`, combined with `\nopagebreak[4]`, `\widowpenalty=10000`, and `\clubpenalty=10000`). That guarantees a section title like **Skills** or **Education** is never left orphaned at the bottom of Page 1 while its items start on Page 2.

After local compilation (`latexmk`, `pdflatex`, or `tectonic`, detected automatically by `detect_pdf_compiler()`), PushRank automatically runs `_inspect_pdf_visual_and_ats()`:

| QA Signal | How It Is Checked | What Triggers a Layout Adjustment Flag |
|---|---|---|
| **ATS Text Extraction** | Native macOS `PDFKit` (via Swift, zero extra deps) or Linux `pdftotext` fallback | Empty extracted text, or missing candidate full name / email |
| **PNG Page Previews** | Native macOS `PDFKit` rasterization (`1.5x`) or `pdftoppm -png -r 120` | Generates `cv_page-1.png`, `cv_page-2.png`, ... alongside `cv.pdf` |
| **Margin Overflow** | Parses TeX compiler logs for `Overfull \hbox` | Any `Overfull \hbox` count > 0 |
| **Orphan Headings** | Inspects last non-empty text line on non-final pages against known section titles | Section heading stranded at the bottom of Page `N` |
| **Natural Continuation Flow** | Measures per-page `vertical_fill_ratio` and `bottom_whitespace_ratio` from rendered pixel rows | Multi-page CV with Page 1 fill `< 78%` (prevents artificial 50/50 split), tiny trailing spillover on final page `< 18%`, or cramped bottom edge `< 3%` |

<details>
<summary>Custom <code>.tex</code> template placeholder contract</summary>

Any `.tex` file saved under `~/.pushrank/templates/<name>.tex` or passed via `--template` / `custom_template_path` can use these seven deterministic substitution tokens:

| Token | Replaced With |
|---|---|
| `__PAPER__` | `letterpaper` or `a4paper` |
| `__PDF_TITLE__` | Escaped `<Full Name> - <Target Role>` |
| `__PDF_AUTHOR__` | Escaped candidate full name |
| `__FULL_NAME__` | Escaped candidate full name |
| `__CONTACT_LINE1__` | Location · Phone · Email (`\href{mailto:...}`) |
| `__CONTACT_LINE2_BLOCK__` | Optional second line with Portfolio · LinkedIn · GitHub links |
| `__BODY__` | Rendered LaTeX sections using `\cvsection`, `\entryhead`, `\compacthead`, `\awardrow`, and `cvitems` |

</details>

---

## Master Profile Vault & Privacy Boundary

Your career history is stored locally in `~/.pushrank/profile.json` (`schema_version: "2.0"`) with atomic writes (`write_json_atomic`) so interrupted saves never corrupt your vault.

| Execution Mode | Contact PII (`identity`: name, email, phone, links) | Work/Project Evidence | Outbound Network Calls |
|---|---|---|---|
| **Offline CLI** (`init`, `profile`, `gap`, `audit`, `build`, `doctor`) | Stays 100% on local disk | Stays 100% on local disk | **0** |
| **AI Agent via MCP** (`pushrank mcp`) | **Redacted by default** in `get_profile` (`include_contact_pii: false`); injected locally only during `build_resume` LaTeX rendering | Shared with your local/configured MCP host agent during drafting | Managed solely by your MCP host |
| **Standalone CLI BYOK** (`pushrank tailor`) | **Stripped before outbound request** via `sanitize_profile_for_llm()` — never sent to OpenRouter/Ollama | Sent only after explicit interactive `[y/N]` consent or `--approve-send` | 1 call to your configured BYOK endpoint |

<details>
<summary>Master Profile Vault v2.0 schema overview (<code>~/.pushrank/profile.json</code>)</summary>

```json
{
  "schema_version": "2.0",
  "snapshot_date": "2026-12-19",
  "identity": {
    "full_name": "Nadia Kusuma",
    "preferred_name": "Nadia",
    "location": "Jakarta, Indonesia",
    "email": "nadia.kusuma@example.com",
    "phone": "+62-812-0000-0000",
    "linkedin": "https://linkedin.com/in/nadia-kusuma-example",
    "portfolio": "https://nadia-example.dev",
    "github": "https://github.com/nadia-kusuma-example"
  },
  "positioning": "Backend and Platform Engineer focused on reliable APIs...",
  "education": [
    {
      "id": "edu-1",
      "institution": "Institut Teknologi Nusantara (Synthetic)",
      "program": "B.Sc. in Informatics Engineering",
      "period": "2019 -- 2023",
      "gpa": "3.78 / 4.00",
      "thesis": "Automated Schema Regression Testing for Payment Microservices"
    }
  ],
  "experience": [
    {
      "id": "exp-1",
      "organization": "PT Pembayaran Contoh",
      "role": "Backend Engineer",
      "period": "Aug 2023 -- Present",
      "location": "Jakarta, Indonesia",
      "caution": "Assisted migration on PostgreSQL; do not escalate to 'led migration'.",
      "evidence": [
        {
          "id": "exp-1-ev-1",
          "text": "Membangun dan memelihara layanan API pembayaran dengan Python FastAPI yang melayani 500K transaksi bulanan.",
          "source": "S1",
          "confirmed": true,
          "version": 1
        }
      ]
    }
  ],
  "leadership": [],
  "projects": [
    {
      "id": "proj-1",
      "name": "Local Ledger Verifier",
      "project_type": "CLI Tool",
      "status": "prototype",
      "period": "2025",
      "evidence": [
        {
          "id": "proj-1-ev-1",
          "text": "Built a prototype Python and SQLite CLI reconciliation tool validating 10,000 synthetic settlement rows in under 2 seconds.",
          "confirmed": true
        }
      ]
    }
  ],
  "skills": {
    "categories": {
      "Languages": ["Python", "SQL", "TypeScript"],
      "Infrastructure": ["PostgreSQL", "Docker", "GitHub Actions"]
    },
    "conditional": []
  },
  "credentials": [],
  "honors": [],
  "languages": [{ "language": "English", "level": "Professional" }],
  "preferences": {
    "conversation_language": "id",
    "cv_language": "en",
    "default_template": "general",
    "pages": 2,
    "paper_size": "letter",
    "excluded": ["Legacy Campus Static Site"]
  }
}
```

</details>

---

## Standalone CLI & Optional BYOK

### Complete Command Reference

| Command | Mode | Description | Key Flags |
|---|---|---|---|
| `pushrank doctor` | Offline | Checks Python version, Vault status, available templates, local PDF compiler, and optional BYOK | `--profile` |
| `pushrank init` | Offline | Creates `~/.pushrank/profile.json` interactively, from synthetic sample, or from plain-text CV | `--sample`, `--from-cv`, `--name`, `--email`, `--non-interactive`, `--force`, `--profile` |
| `pushrank profile` | Offline | Prints Vault entry counts, confirmed fact counts, and preferences | `--profile` |
| `pushrank gap` | Offline | Runs 3-tier JD gap analysis (`direct` / `transferable` / `gap`) + skippable questions | `--jd`, `--jd-text`, `--max-questions`, `--profile` |
| `pushrank audit` | Offline | Runs the 8-lock deterministic Audit Gate on a `ResumeSpec` JSON (exits `1` on violations) | `--spec`, `--profile` |
| `pushrank build` | Offline | Runs Audit Gate → renders LaTeX → compiles local PDF + visual/ATS QA | `--spec`, `--template`, `--paper letter\|a4`, `--out`, `--no-pdf`, `--profile` |
| `pushrank templates` | Offline | Lists built-in + `~/.pushrank/templates/*.tex` templates and detected TeX compiler | — |
| `pushrank history` | Offline | Queries `~/.pushrank/applications/ledger.json` for past CV snapshots and claimed `evidence_ids` | `--company`, `--role`, `--limit`, `--ledger` |
| `pushrank setup-agent` | Offline | Prints or auto-installs MCP config + `SKILL.md` for AI agents | `--target mcp\|codex\|claude\|cursor\|local\|zips`, `--apply`, `--mcp-config`, `--dest`, `--profile`, `--output-dir` |
| `pushrank mcp` | Local stdio | Starts the JSON-RPC 2.0 MCP server over `stdin`/`stdout` | `--profile`, `--output-dir` |
| `pushrank setup-byok` | Offline | Saves optional OpenRouter, Ollama, or custom OpenAI-compatible CLI config to `~/.config/pushrank/byok.env` (`0600`) | `--provider`, `--endpoint`, `--model`, `--api-key-env`, `--timeout`, `--env-file` |
| `pushrank tailor` | Interactive BYOK | End-to-end CLI flow: JD gap dialog → template prompt → explicit consent → BYOK draft → Audit Gate → LaTeX/PDF | `--jd`, `--jd-text`, `--role`, `--company`, `--template`, `--paper`, `--pages`, `--out`, `--model`, `--approve-send`, `--non-interactive`, `--no-pdf` |
| `pushrank version` | Offline / network | Prints the installed version; `--check` compares with the latest PyPI release (also `pushrank --version` / `-V`) | `--check`, `--json` |
| `pushrank help` | Offline | Shows the command overview, or detailed help for one command (`pushrank help build`); `pushrank` alone does the same | `<command>` |
| `pushrank completion` | Offline | Prints a bash or zsh tab-completion script | `bash`, `zsh` |

Mistyped commands get a suggestion (`pushrank biuld` → *Did you mean 'build'?*). To enable tab completion:

```bash
echo 'eval "$(pushrank completion zsh)"' >> ~/.zshrc    # or: bash >> ~/.bashrc
```

### Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `PUSHRANK_PROFILE` | `~/.pushrank/profile.json` | Override default Master Profile Vault location (CLI `--profile` takes precedence) |
| `OPENROUTER_API_KEY` | *(unset)* | Read by `pushrank setup-byok` (never needed in MCP mode) |
| `PUSHRANK_BYOK_PROVIDER` | `openrouter` | BYOK provider (`openrouter`, `ollama`, or custom OpenAI-compatible) |
| `PUSHRANK_BYOK_ENDPOINT` | `https://openrouter.ai/api/v1` | OpenAI-compatible base URL (Ollama default: `http://127.0.0.1:11434/v1`) |
| `PUSHRANK_BYOK_MODEL` | `nvidia/nemotron-3-ultra-550b-a55b:free` | Default BYOK model slug (Ollama default: `qwen2.5:7b`) |
| `PUSHRANK_BYOK_API_KEY` | *(from `byok.env`)* | Optional runtime override for BYOK API key |
| `PUSHRANK_BYOK_TIMEOUT` | `60.0` | HTTP timeout in seconds for standalone CLI BYOK requests |

<details>
<summary>Local Ollama BYOK example (100% air-gapped standalone CLI)</summary>

```bash
pushrank setup-byok --provider ollama --model qwen2.5:7b
pushrank tailor \
  --jd examples/sample_jd.txt \
  --role "Backend Engineer" \
  --company "Acme Corp" \
  --template mit \
  --out ~/.pushrank/output/cv_acme_local
```

</details>

---

## Verification & Adversarial Tests

Every PR and push to `main` runs GitHub Actions CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) across **Python 3.11 and 3.12**, checking Ruff lint (`ruff check src tests benchmarks _build_backend.py`) and executing all **18 automated tests** in [`tests/test_pushrank_core.py`](tests/test_pushrank_core.py) — including regression enforcement on the reproducible 36-case cross-domain methodology benchmark ([`benchmarks/eval_methodology.py`](benchmarks/eval_methodology.py), [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md)).

### Cross-Domain Methodology Benchmark (`N = 36`, 6 Industries, Bilingual ID/EN)

| Verification Regime | Honest FPR (N=12) | Symbolic Precision (N=20) | Symbolic Recall (N=20) | Symbolic F1 |
|---|---:|---:|---:|---:|
| **Baseline A:** Lexical Overlap ≥ 0.50 *(v0.1)* | 83.3% (10/12) | 61.5% | 80.0% (16/20) | 69.6% |
| **Baseline B:** 7-Lock Structural Gate *(v0.2)* | 0.0% (0/12) | 100.0% | 60.0% (12/20) | 75.0% |
| **PushRank v0.3:** 8-Lock Domain-Agnostic Gate | **0.0% (0/12)** | **100.0%** | **100.0% (20/20)** | **100.0%** |

> **Transparent Scope Boundary:** Across **4** additional pure common-noun substitution cases (`Partition 3`, e.g., *inventory spreadsheet* → *payroll spreadsheet* with no new metrics, acronyms, or prestige qualifiers), `0/4` are symbolically blocked by design — which is why PushRank pairs Tier 1 (8 hard symbolic locks) with Tier 2 (mandatory 1-to-1 Provenance Table `cv_audit.md`).

Reproduce locally:

```bash
ruff check src tests benchmarks _build_backend.py
pytest tests/ -v
python3 benchmarks/eval_methodology.py --json-out benchmarks/results.json
```

---

## Repository

| Path | Contents |
|---|---|
| [`src/pushrank/schema.py`](src/pushrank/schema.py) | Canonical Master Profile Vault v2.0 & `ResumeSpec` dataclasses, SHA-256 content hashes, atomic JSON I/O, structured `SchemaError` |
| [`src/pushrank/vault.py`](src/pushrank/vault.py) | Local vault resolution (`~/.pushrank/profile.json`), confirmed evidence persistence, synthetic sample profile (zero PII), `sanitize_profile_for_llm()` |
| [`src/pushrank/matcher.py`](src/pushrank/matcher.py) | Strict boundary tool/keyword detector (`term_matches`, `detect_tools_in_text`) and 3-tier JD gap classifier (`analyze_job_gap`) |
| [`src/pushrank/auditor.py`](src/pushrank/auditor.py) | 8-lock deterministic anti-overclaim Audit Gate (`audit_resume_spec`), context-aware metric lock, domain-agnostic entity guard, prestige/audience guard, hireability lints |
| [`src/pushrank/ledger.py`](src/pushrank/ledger.py) | Immutable local Application Ledger (`~/.pushrank/applications/ledger.json`) for post-submission interview traceability |
| [`src/pushrank/latex.py`](src/pushrank/latex.py) | Built-in pure LaTeX2e templates (`general`, `harvard`, `mit`), custom `.tex` loader, escaping, isolated local TeX compilation, PDFKit/Poppler visual & ATS QA |
| [`src/pushrank/mcp_server.py`](src/pushrank/mcp_server.py) | Zero-dependency JSON-RPC 2.0 MCP `stdio` server exposing 7 tools (including `list_applications`) and the `tailor_cv` prompt |
| [`src/pushrank/skill_kit.py`](src/pushrank/skill_kit.py) | Universal `SKILL.md` / `Skill.md` generator, Codex TOML & Claude/Cursor JSON safe config mergers, and `.zip` skill packager |
| [`src/pushrank/byok.py`](src/pushrank/byok.py) | Optional OpenRouter / Ollama / OpenAI-compatible BYOK drafter for standalone CLI with `0600` credential storage |
| [`src/pushrank/cli.py`](src/pushrank/cli.py) | Entrypoint for `pushrank` CLI (`init`, `profile`, `gap`, `audit`, `build`, `templates`, `history`, `tailor`, `setup-byok`, `setup-agent`, `mcp`, `doctor`) |
| [`tests/test_pushrank_core.py`](tests/test_pushrank_core.py) | 18 deterministic, adversarial, cross-domain, ledger, MCP E2E, LaTeX/PDF compile, and benchmark regression tests |
| [`benchmarks/`](benchmarks/) | 36-case synthetic cross-domain corpus ([`cases.json`](benchmarks/cases.json)), evaluation harness ([`eval_methodology.py`](benchmarks/eval_methodology.py)), and reproducible JSON output ([`results.json`](benchmarks/results.json)) |
| [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) | Formal two-tier verification specification, empirical evaluation, and explicit symbolic scope boundaries |
| [`examples/`](examples/) | Synthetic job description ([`sample_jd.txt`](examples/sample_jd.txt)) and audited spec ([`sample_spec.json`](examples/sample_spec.json)) |
| [`_build_backend.py`](_build_backend.py) | Zero-dependency stdlib PEP 517 sdist/wheel/editable build backend |
| [`.github/workflows/ci.yml`](.github/workflows/ci.yml) | GitHub Actions matrix CI (Python 3.11 & 3.12, Ruff + pytest) |

---

## Documentation, Community & Contributing

- **Website:** [https://push-rank.com](https://push-rank.com)
- **Full Documentation Wiki:** [https://push-rank.com/docs](https://push-rank.com/docs)
- **Contributing:** New ATS-safe LaTeX templates, stronger deterministic audit rules, adversarial test cases, and MCP host integrations are welcome — see [`CONTRIBUTING.md`](CONTRIBUTING.md).
- **Security & Privacy:** Never commit personal CVs or API keys; report vulnerabilities via [`SECURITY.md`](SECURITY.md).
- **Code of Conduct:** [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).

## Citation

If you use PushRank or its deterministic CV audit rules in tooling, benchmarks, or research, please cite it using GitHub's **Cite this repository** button ([`CITATION.cff`](CITATION.cff)) or:

```bibtex
@software{pushrank2026,
  author  = {{Antech-Antech-Async (PushRank)}},
  title   = {PushRank: Agent-Native, Evidence-Grounded CV Tailoring Engine & LaTeX Builder},
  year    = {2026},
  version = {0.2.0-alpha.3},
  url     = {https://push-rank.com},
  code    = {https://github.com/Antech-Antech-Async/pushrank},
  license = {Apache-2.0}
}
```

## License

Licensed under the **Apache License 2.0** — see [`LICENSE`](LICENSE).
