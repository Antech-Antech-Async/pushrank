# PushRank (`pushrank` v0.2.0-alpha)

**Agent-native, evidence-grounded CV tailoring engine, MCP server, and deterministic LaTeX/PDF builder (`Apache-2.0`).**

Paste a Job Description into your AI Agent (Codex, Claude Desktop, Claude Code, Cursor, Windsurf, T3 Code) or CLI -> confirm missing experience gaps and template choice in a brief dialog -> let PushRank's deterministic Audit Gate and LaTeX compiler produce a clean, ATS-readable PDF CV backed by your local Master Profile Vault.

- **Zero runtime dependencies:** pure Python 3.11+ standard library (`dependencies = []`, `build-system.requires = []`).
- **Agent-native first (Zero BYOK needed in MCP mode):** your AI Agent handles reading, rewriting, grammar, and confirmation dialogs; PushRank owns the persistent local Vault, deterministic anti-overclaim Gate, and LaTeX/PDF compilation with automated visual QA.
- **Standalone CLI supported:** `pushrank tailor` retains optional OpenRouter/Ollama BYOK with explicit consent and strict PII stripping (`identity` is never sent to external LLMs).
- **Templates your way:** built-in `general` (default clean sans-serif), `harvard` (classic serif), and `mit` (technical single-column)—or pass your own custom `.tex` template anytime.

---

## 1. Install (3 Minutes, Zero External Dependencies)

```bash
pip install "git+https://github.com/Antech-Antech-Async/pushrank.git"
pushrank doctor
```

Or from a local checkout:

```bash
pip install .
```

Initialize your local Master Profile Vault (`~/.pushrank/profile.json`) via CLI—or skip straight to Section 2 and paste your CV directly inside your AI Agent chat:

```bash
pushrank init              # Interactive setup
pushrank init --sample     # 100% synthetic sample profile
pushrank init --from-cv my_cv.txt
```

---

## 2. Connect to Your AI Agent (Recommended — Zero API Key Setup)

Register both the **MCP server (`stdio`)** and universal **`SKILL.md`** in one command:

```bash
pushrank setup-agent --target codex --apply   # Codex SKILL.md + ~/.codex/config.toml
pushrank setup-agent --target claude --apply  # Claude Skill.md + Claude Desktop MCP config
pushrank setup-agent --target cursor --apply  # ~/.cursor/mcp.json
pushrank setup-agent --target mcp             # Print raw mcpServers JSON snippet
pushrank setup-agent --target zips            # Build distributable Claude & Codex .zip bundles
```

### Exposed MCP Tools & Prompt (`pushrank mcp`)
- `init_profile` — create `~/.pushrank/profile.json` from CV/bio pasted in chat (`user_confirmed: true`).
- `get_profile` — read local Master Profile Vault (contact PII stays local by default; injected only at LaTeX render time).
- `analyze_job_gap` — classify JD requirements into **Direct**, **Transferable**, or **Gap**, returning skippable clarification questions + available templates.
- `save_evidence` — save newly confirmed experience/projects into `~/.pushrank/profile.json` (`user_confirmed: true`).
- `audit_draft` — enforce deterministic anti-overclaim locks and return a side-by-side provenance table.
- `build_resume` — run Audit Gate -> render LaTeX (`general` | `harvard` | `mit` | `custom_template_path`) -> compile local PDF (`latexmk` / `pdflatex` / `tectonic`) -> run automated visual/whitespace + ATS QA -> save neatly to `~/.pushrank/output/<output_name>/`.
- Prompt `tailor_cv` — turnkey interactive workflow prompt.

---

## 3. Standalone CLI Mode (Optional OpenRouter / Ollama BYOK)

```bash
export OPENROUTER_API_KEY="sk-or-v1-..."
pushrank setup-byok

# Interactive gap dialog + template prompt (default or custom .tex) -> Audit -> PDF
pushrank tailor \
  --jd examples/sample_jd.txt \
  --role "Backend Engineer" \
  --company "Acme Corp" \
  --out ~/.pushrank/output/cv_acme_backend
```

Deterministic offline commands (zero LLM / zero network):

```bash
pushrank gap --jd examples/sample_jd.txt
pushrank audit --spec examples/sample_spec.json
pushrank build --spec examples/sample_spec.json --template general --out ./output/cv
pushrank build --spec examples/sample_spec.json --template ~/my_template.tex --out ./output/cv_custom
pushrank templates
```

---

## 4. Deterministic Audit Gate (What Cannot Be Bypassed)

| Guardrail | What It Enforces |
|---|---|
| **Identity Lock** | Company, role, period, institution, and GPA are pulled from `~/.pushrank/profile.json` by ID—never re-typed by an LLM. |
| **Metric Lock** | Every number, percentage, or currency figure in a bullet must exist in its cited confirmed evidence. |
| **Unlisted-Tool Guard** | Flags technologies/tools (e.g. `AWS`, `Kubernetes`, `Kafka`) absent from cited evidence or confirmed skills. |
| **Role-Escalation Guard** | Blocks upgrading supportive evidence (`membantu`, `assisted`, `intern`) into leadership verbs (`led`, `managed`, `orchestrated`, `pioneered`). |
| **Scope-vs-Outcome Guard** | Blocks turning platform scope (`served 500K users`) into personal growth claims (`grew users to 500K`). |
| **Project Status Guard** | Blocks claiming commercial/production launch for `concept` or `prototype` projects. |
| **Exclusion & Placeholder Lock** | Blocks items listed in `preferences.excluded` and unresolved `[TBD]` / `[Full Name]` placeholders. |

---

## 5. LaTeX Templates & Natural Pagination QA

| Template | Layout | Notes |
|---|---|---|
| `general` *(default)* | Clean sans-serif single-column (`\sfdefault`) | Balanced readability, zero forced page breaks |
| `harvard` | Classic serif single-column | Traditional executive/academic hierarchy |
| `mit` | Compact technical single-column | Engineering & product focus |
| Custom `.tex` | Your own LaTeX file | Pass `--template path/to/file.tex`, `custom_template_path`, or place in `~/.pushrank/templates/` |

Built-in templates use pure LaTeX2e (`\cvneedspace` anti-orphan headings, `\widowpenalty=10000`, `glyphtounicode`, zero `--shell-escape`). After compiling, PushRank automatically renders PNG page previews and checks ATS text extraction, orphan headings, `Overfull \hbox`, and natural page flow (Page 1 flows full to the bottom margin; Page 2 continues cleanly).

---

## 6. Contributing & License

See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md), and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Licensed under **Apache License 2.0** ([LICENSE](LICENSE)).
