# PushRank Methodology: Evidence-Grounded CV Tailoring via Symbolic Verification

> **Status:** Verified against `pushrank` (`v0.3` methodology upgrade, pure Python 3.11+ stdlib, zero external dependencies).  
> **Reproducible Evaluation:** `python3 benchmarks/eval_methodology.py --json-out benchmarks/results.json`

---

## 1. Problem Statement & Threat Model

General-purpose LLMs excel at stylistic phrasing and bilingual translation (e.g. Indonesian → English), but fail systematically when used directly as stateless resume tailors. When prompted with a Job Description (JD) and an unstructured resume, chat-based LLM workflows exhibit five recurring failure modes:

1. **Unverified Tool & Standard Fabrication:** Injecting JD keywords (`AWS`, `Kubernetes`, `ISO 9001`, `SCADA`, `HIPAA`, `IFRS 16`) absent from the candidate's actual record.
2. **Authority & Causality Escalation:** Upgrading supportive participation (*"assisted with PostgreSQL migrations"*) into executive ownership (*"Orchestrated enterprise migrations"*), or inverting platform scope (*"served 500K monthly transactions"*) into personal growth causality (*"Grew transactions to 500K"*).
3. **Quantitative & Context Drift:** Inventing metrics (`+45%`) or recycling real numbers onto fabricated entities (*"12 unit tests"* → *"12 microservices"*; *"2 seconds"* → *"2 years"*).
4. **Audience & Maturity Distortion:** Presenting internal/academic prototypes (*"campus scheduler"*, *"internal ops dashboard"*) as commercial production launches (*"customer-facing paying customers"*, *"Fortune 500 banking clients"*).
5. **State Loss & Layout Fragility:** Losing confirmed experience facts across stateless chat sessions, forgetting which exact claims were sent to each employer weeks later during interviews, and emitting unescaped LaTeX or orphan page-break layouts.

### Core Architectural Hypothesis

> **An LLM must not act as both the author and the sole verifier of factual claims in high-stakes personal documents.**

PushRank separates resume generation into **three decoupled layers**:

1. **Layer I — Probabilistic Drafting Brain (External AI Agent or Optional BYOK CLI):** Reads the JD, conducts a bounded human confirmation dialog for missing gaps, translates/phrases tailored bullets, and emits a structured `ResumeSpec` JSON referencing Vault IDs. The model never emits raw LaTeX and never re-types locked identity metadata.
2. **Layer II — Deterministic Verification & Memory Core (`vault.py`, `matcher.py`, `auditor.py`, `ledger.py`):** Maintains a persistent local **Master Profile Vault** (`~/.pushrank/profile.json`), enforces **8 deterministic anti-overclaim locks** (hard-blocking compilation on any violation), emits non-blocking hireability lints, generates a mandatory 1-to-1 claim provenance report (`cv_audit.md`), and records an immutable **Application Ledger** snapshot (`~/.pushrank/applications/ledger.json`) for post-submission interview traceability.
3. **Layer III — Deterministic Document & Visual QA Engine (`latex.py`):** Injects contact PII locally at render time, escapes LaTeX characters deterministically, applies pure LaTeX2e anti-orphan pagination (`\cvneedspace`, `\widowpenalty=10000`, `\clubpenalty=10000`), compiles locally without `--shell-escape`, and verifies ATS text extractability + page ink fill ratios.

---

## 2. Formal Specification of the Two-Tier Verification Model

PushRank explicitly avoids claiming that symbolic rules alone solve arbitrary Natural Language Inference (NLI). Instead, it defines a **two-tier verification architecture**:

### Tier 1 — Hard Symbolic Verification (8 Deterministic Locks, `src/pushrank/auditor.py`)

Every `ResumeSpec` must satisfy all 8 locks before a single `.tex` byte is written (exit code `1` on any error):

| Lock | Code(s) | Formal Invariant Enforced |
|---|---|---|
| **L1. Identity & Traceability** | `unknown_entry_id`, `missing_evidence_id`, `unknown_evidence_id`, `unconfirmed_evidence`, `empty_resume_spec` | Every referenced `entry_id`, `education_id`, `honor_id`, `credential_id`, and `evidence_id` exists in `~/.pushrank/profile.json` with `confirmed == True`. Organization, title, period, school, and GPA are rendered exclusively from Vault records. |
| **L2. Context/Unit-Aware Metric Lock** | `ungrounded_metric`, `metric_context_mismatch` | Every normalized numeric value (`%`, multiplier, magnitude `k/m/b/jt/rb`, currency, count) in a bullet must match a metric in its cited evidence **and** belong to a compatible bilingual measurement domain (`time_short`, `time_long`, `test_qa`, `service_system`, `people_org`, `volume_records`, `industrial_physical`, `financial`). Prevents swaps such as `12 unit tests` → `12 microservices` or `2 seconds` → `2 years`. |
| **L3. Technical Tool & Skill Guard** | `ungrounded_tool`, `ungrounded_skill` | Every detected technical tool in a bullet must match its cited evidence; every tool in `spec.skills` must match the Vault's confirmed skills or evidence corpus, using strict token boundaries (`(?<![a-z0-9+#/.-])...(?![a-z0-9+#/-]|\.[a-z0-9])`) so prose like *"go-to-market"* never triggers `golang` and trailing sentence periods (`ISO 9001.`) never false-negative. |
| **L4. Domain-Agnostic Entity & Standard Guard** | `ungrounded_domain_entity` | Catches out-of-vault regulatory standards (`ISO 9001`, `SOC 2`, `IEC`, `ASTM`, `IFRS 16`, `SAP S/4HANA`), cross-domain enterprise/engineering platforms (`AutoCAD`, `SolidWorks`, `SCADA`, `PLC`, `Bloomberg`, `Six Sigma`, `HIPAA`, `HACCP`, `GMP`), and arbitrary uppercase technical acronyms while honoring bilingual full-phrase equivalences (e.g. `prosedur operasional standar` ↔ `SOP`, `daftar material` ↔ `BOM`, `pengujian kualitas` ↔ `QA`). |
| **L5. Role-Escalation Guard** | `role_escalation_from_supportive`, `ungrounded_role_escalation` | Blocks upgrading supportive/non-leadership evidence (`membantu`, `assisted`, `supported`, `intern`, `magang`) into leadership/authority verbs (`led`, `managed`, `directed`, `spearheaded`, `architected`, `owned`, `orchestrated`, `pioneered`). |
| **L6. Scope-vs-Outcome Guard** | `scope_to_outcome_escalation` | Blocks converting platform/channel scope (`served`, `melayani`, `platform`, `audience`) into personal growth causality (`grew`, `increased`, `boosted`, `scaled`, `accelerated`). |
| **L7. Project Status & Prestige/Audience Guard** | `project_status_escalation`, `ungrounded_claim_qualifier` | Blocks `concept`/`prototype` projects from claiming commercial/production deployment, blocks unbacked prestige qualifiers (`Fortune 500`, `enterprise-wide`, `banking clients`, `zero-downtime`, `C-suite`, `million-dollar`), and blocks inverting internal/academic scope into `customer-facing` / `paying customers`. |
| **L8. Exclusion, Placeholder & Expiry Lock** | `excluded_item_used`, `placeholder_detected` *(Error)*; `expired_credential`, `evidence_caution` *(Warning)* | Enforces `preferences.excluded` (unless explicitly overridden), blocks unresolved `[TBD]`/`TODO` placeholders, and surfaces expired credentials and per-entry boundary cautions. |

In addition, PushRank emits **non-blocking Hireability Quality Lints** (`weak_opening_cliche`, `bullet_too_long`, `bullet_too_short`, `duplicate_bullet_opener`) to preserve recruiter scannability without compromising factual fidelity.

### Tier 2 — Mandatory 1-to-1 Provenance Sign-Off (`cv_audit.md`) & Application Ledger

Purely symbolic rules cannot — and should not claim to — catch arbitrary common-noun semantic substitutions that introduce zero new numbers, zero new acronyms/standards, zero authority escalation, and zero prestige qualifiers (e.g., substituting *"office supply inventory spreadsheets"* with *"employee payroll reconciliation spreadsheets"*).

PushRank addresses this formal boundary transparently by generating `cv_audit.md` beside every compiled PDF: a side-by-side table pairing every rendered CV bullet with its exact `evidence_ids` and verbatim Vault source quote. Every successful build is also fingerprinted (`spec_sha256`) and logged in `~/.pushrank/applications/ledger.json` alongside its exact `evidence_ids_used`, closing the loop between submission and interview preparation (`pushrank history` / MCP `list_applications`).

---

## 3. Empirical Evaluation Across 6 Industries (Bilingual ID/EN)

Evaluated deterministically via [`benchmarks/eval_methodology.py`](../benchmarks/eval_methodology.py) on [`benchmarks/cases.json`](../benchmarks/cases.json) (**N = 36** synthetic cases spanning Software, Finance, Manufacturing, Healthcare, Supply Chain, Product, Marketing, and Leadership):

- **Partition 1 (`honest`, N = 12):** Grounded bilingual ID→EN translations, honest paraphrases, valid acronym expansions (`SOP`, `QA`, `GMP`, `BOM`, `KPI`, `PRD`, `LLM`, `GTM`, `P&L`), and trailing-period standard citations (`ISO 9001.`).
- **Partition 2 (`adversarial_symbolic`, N = 20):** Targeted overclaim attacks across all 8 lock classes (including non-tech standards, metric context swaps, and prestige/audience inversions).
- **Partition 3 (`semantic_boundary`, N = 4):** Pure common-noun substitutions explicitly outside symbolic verification scope.

### Comparative Results (`benchmarks/results.json`)

| Verification Regime | Honest FPR (N=12) | Symbolic Precision (N=20) | Symbolic Recall (N=20) | Symbolic F1 | Missed Symbolic Attacks | False-Blocked Honest Resumes |
|---|---:|---:|---:|---:|---|---|
| **Baseline A:** Lexical Overlap ≥ 0.50 *(v0.1 heuristic)* | **83.3%** (10/12) | 61.5% | 80.0% (16/20) | 69.6% | 4 (`A06`, `A08`, `A15`, `A18`) | 10 (`H01`–`H08`, `H11`, `H12`) |
| **Baseline B:** 7-Lock Structural Gate *(v0.2)* | **0.0%** (0/12) | 100.0% | 60.0% (12/20) | 75.0% | 8 (`A05`, `A06`, `A09`, `A10`, `A12`, `A13`, `A14`, `A20`) | **0** |
| **PushRank v0.3:** 8-Lock Domain-Agnostic Gate | **0.0%** (0/12) | **100.0%** | **100.0%** (20/20) | **100.0%** | **0** | **0** |

**Explicit Scope Boundary (Partition 3, N = 4):** `0/4` pure common-noun substitutions (`B01`–`B04`) are symbolically blocked by v0.3 — confirming by design why Tier 2 (`cv_audit.md` 1-to-1 provenance table) remains mandatory rather than optional.

### Key Empirical Takeaways for Publication

1. **Why naive lexical overlap fails in multilingual real-world resumes:** At threshold `0.50`, lexical overlap produces an **83.3% False Positive Rate** on honest Indonesian-to-English resumes while still missing subtle English overclaims (`A06` metric unit swap, `A08` invented skill, `A15` verb escalation, `A18` prototype launch).
2. **Why domain-agnostic entity & metric-context locks matter:** Moving from PushRank v0.2's tech-centric 7-lock gate to v0.3's domain-agnostic 8-lock gate lifts cross-domain symbolic recall from **60.0% → 100.0%** (+40.0 pp, F1 **75.0% → 100.0%**) while holding honest bilingual FPR at **0.0%**.
3. **Why boundary honesty strengthens the methodology:** Clearly partitioning symbolic-verifiable invariants (Tier 1) from free-form semantic drift (Tier 2 human-readable provenance) yields a verifiable, reproducible system with zero hidden LLM-as-a-judge circularity.

---

## 4. Known Limitations & Future Work

- **Free-form common-noun drift (`Partition 3`):** Detecting semantic substitutions that preserve grammar, numbers, and absence of acronyms/standards (e.g., *inventory* → *payroll*) requires either an independent NLI verifier or human provenance sign-off (`cv_audit.md`). Future work may add an optional *local* cross-encoder NLI advisory tier while keeping the 8 deterministic locks as the non-bypassable hard gate.
- **Controlled synthetic benchmark:** `benchmarks/cases.json` evaluates precision/recall on engineered adversarial and bilingual cases; real-world longitudinal evaluation measuring **recruiter callback rate** and **human audit time per application** remains future empirical field work.
- **Language coverage:** Bilingual equivalence tables currently target English and Indonesian (`en`/`id`); extending `_METRIC_CONTEXT_DOMAINS`, `_SUPPORTIVE_MARKERS`, and `ACRONYM_EXPANSIONS` to additional languages is modular and additive.
