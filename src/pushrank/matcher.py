"""Domain-agnostic JD parser and 3-tier gap analyzer (direct | transferable | gap)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from pushrank.schema import Profile

# Known specific technical & professional tools (used for precise keyword extraction & audit).
# Note: "go" is intentionally NOT matched blindly lowercase because of "go-to-market" / verb "go".
KNOWN_TOOLS: tuple[str, ...] = (
    "python",
    "javascript",
    "typescript",
    "react",
    "next.js",
    "vue",
    "angular",
    "node.js",
    "golang",
    "java",
    "c++",
    "c#",
    "rust",
    "swift",
    "kotlin",
    "php",
    "laravel",
    "ruby",
    "scala",
    "flutter",
    "sql",
    "postgresql",
    "mysql",
    "sqlite",
    "mongodb",
    "redis",
    "elasticsearch",
    "snowflake",
    "bigquery",
    "dbt",
    "airflow",
    "spark",
    "kafka",
    "docker",
    "kubernetes",
    "terraform",
    "ansible",
    "helm",
    "aws",
    "gcp",
    "azure",
    "graphql",
    "rest",
    "grpc",
    "ci/cd",
    "github actions",
    "gitlab ci",
    "jenkins",
    "fastapi",
    "django",
    "flask",
    "spring",
    "pytest",
    "jest",
    "playwright",
    "cypress",
    "prometheus",
    "grafana",
    "datadog",
    "opentelemetry",
    "pytorch",
    "tensorflow",
    "scikit-learn",
    "langchain",
    "figma",
    "jira",
    "notion",
    "tableau",
    "power bi",
    "looker",
    "excel",
    "sap",
    "salesforce",
    "hubspot",
    "ga4",
    "mixpanel",
    "amplitude",
    "linux",
    "git",
)

# Cross-domain enterprise, engineering, finance, manufacturing & clinical systems/standards
# beyond software tooling. Matched case-insensitively with strict token boundaries.
KNOWN_DOMAIN_ENTITIES: tuple[str, ...] = (
    "autocad",
    "solidworks",
    "catia",
    "revit",
    "ansys",
    "matlab",
    "simulink",
    "labview",
    "etabs",
    "siemens",
    "rockwell",
    "allen-bradley",
    "modbus",
    "opc-ua",
    "scada",
    "plc",
    "hmi",
    "six sigma",
    "lean six sigma",
    "kaizen",
    "kanban",
    "scrum",
    "itil",
    "oracle",
    "netsuite",
    "workday",
    "servicenow",
    "quickbooks",
    "xero",
    "bloomberg",
    "minitab",
    "spss",
    "stata",
    "sas",
    "sharepoint",
    "hipaa",
    "gdpr",
    "ifrs",
    "gaap",
    "haccp",
    "osha",
    "bpom",
    "fda",
    "pci-dss",
    "hl7",
    "fhir",
)

# Strictly syntactic abbreviations (currencies, calendar, legal entity suffixes, locales, degrees)
# that never represent a fabricated skill, standard, or tool claim.
_SAFE_NON_CLAIM_ACRONYMS: frozenset[str] = frozenset(
    {
        "USD",
        "IDR",
        "EUR",
        "GBP",
        "SGD",
        "AUD",
        "JPY",
        "MYR",
        "CNY",
        "INR",
        "FY",
        "Q1",
        "Q2",
        "Q3",
        "Q4",
        "AM",
        "PM",
        "UTC",
        "WIB",
        "WITA",
        "WIT",
        "YOY",
        "MOM",
        "QOQ",
        "PT",
        "CV",
        "TBK",
        "INC",
        "LLC",
        "LTD",
        "CO",
        "HQ",
        "US",
        "USA",
        "UK",
        "EU",
        "ID",
        "EN",
        "SEA",
        "APAC",
        "EMEA",
        "GPA",
        "IPK",
        "BS",
        "BA",
        "MS",
        "MA",
        "MBA",
        "PHD",
        "IT",
        "HR",
        "PR",
        "OPS",
    }
)

# Bilingual acronym <-> full-phrase equivalences so honest English resume shorthand never false-positives
# when the Vault stores the spelled-out phrase in Indonesian or English.
ACRONYM_EXPANSIONS: dict[str, tuple[str, ...]] = {
    "api": ("application programming interface", "endpoint", "layanan api", "antarmuka"),
    "cli": ("command line", "command-line", "terminal"),
    "qa": ("quality assurance", "quality control", "pengujian kualitas", "pengujian fungsional", "unit test", "testing"),
    "qc": ("quality control", "pengendalian mutu", "pengawasan mutu", "quality check"),
    "sop": ("standard operating procedure", "prosedur operasional standar", "prosedur operasi"),
    "kpi": ("key performance indicator", "indikator kinerja"),
    "okr": ("objectives and key results",),
    "roi": ("return on investment", "pengembalian investasi"),
    "prd": ("product requirement", "product requirements", "dokumen kebutuhan produk"),
    "llm": ("large language model", "model bahasa"),
    "ai": ("artificial intelligence", "kecerdasan buatan", "llm", "machine learning"),
    "ml": ("machine learning", "pembelajaran mesin"),
    "ui": ("user interface", "antarmuka pengguna"),
    "ux": ("user experience", "pengalaman pengguna"),
    "db": ("database", "basis data", "postgresql", "mysql", "sqlite", "mongodb"),
    "erp": ("enterprise resource planning", "sap", "netsuite", "oracle"),
    "crm": ("customer relationship management", "salesforce", "hubspot"),
    "bi": ("business intelligence", "power bi", "tableau", "looker"),
    "bom": ("bill of materials", "daftar material"),
    "oee": ("overall equipment effectiveness",),
    "fmea": ("failure mode",),
    "capa": ("corrective and preventive",),
    "gtm": ("go-to-market", "go to market"),
    "ci/cd": ("continuous integration", "continuous delivery", "github actions", "gitlab ci", "jenkins"),
    "etl": ("extract transform load", "data pipeline", "pipeline data"),
    "sla": ("service level agreement", "service-level"),
    "saas": ("software as a service", "software-as-a-service"),
    "r&d": ("research and development", "penelitian dan pengembangan", "riset"),
    "apm": ("associate product manager",),
    "po": ("product owner", "purchase order"),
    "rfq": ("request for quotation",),
    "rfp": ("request for proposal",),
    "p&l": ("profit and loss", "laba rugi"),
    "gmp": ("good manufacturing practice", "cara produksi yang baik"),
    "iso": ("international organization for standardization",),
}

_STANDARD_CODE_RE = re.compile(
    r"\b(?:ISO\s*\d{3,5}(?:-\d+)?|SOC\s*[12](?:\s+Type\s+[I12]+)?|"
    r"IEC\s*\d{4,5}|ASTM\s*[A-Z]?\d{2,5}|IFRS\s*\d{1,2}|SAP\s*S/4HANA|S/4HANA)\b",
    flags=re.IGNORECASE,
)

_ACRONYM_TOKEN_RE = re.compile(r"(?<![A-Za-z0-9])([A-Z]{2,}(?:[/-][A-Z0-9]{2,})?)(?![A-Za-z0-9])")

STOPWORDS: frozenset[str] = frozenset(
    {
        "and",
        "the",
        "with",
        "for",
        "our",
        "you",
        "your",
        "their",
        "from",
        "into",
        "using",
        "used",
        "work",
        "working",
        "experience",
        "strong",
        "good",
        "plus",
        "will",
        "able",
        "have",
        "has",
        "are",
        "was",
        "that",
        "this",
        "them",
        "across",
        "years",
        "year",
        "required",
        "preferred",
        "familiarity",
        "knowledge",
        "skills",
        "ability",
        "team",
        "role",
        "position",
        "looking",
        "dan",
        "yang",
        "untuk",
        "dengan",
        "pada",
        "dari",
        "dalam",
        "atau",
        "pengalaman",
        "mampu",
        "memiliki",
        "serta",
    }
)

SYNONYM_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"kubernetes", "k8s", "gke", "eks", "aks"}),
    frozenset({"postgresql", "postgres", "psql"}),
    frozenset({"javascript", "js", "node", "nodejs", "node.js"}),
    frozenset({"typescript", "ts"}),
    frozenset({"golang", "go"}),
    frozenset({"gcp", "google cloud", "bigquery", "cloud run"}),
    frozenset({"aws", "amazon web services", "ec2", "s3", "lambda", "ecs"}),
    frozenset({"ci/cd", "cicd", "github actions", "gitlab ci", "jenkins"}),
    frozenset({"docker", "container", "containers", "containerized", "kontainerisasi"}),
    frozenset({"database", "basis data", "db"}),
    frozenset({"migration", "migrations", "migrate", "migrasi"}),
    frozenset({"testing", "test", "tests", "pengujian", "qa", "pytest", "jest"}),
    frozenset({"api", "apis", "endpoint", "endpoints", "rest", "graphql"}),
    frozenset({"payment", "payments", "pembayaran", "settlement"}),
    frozenset({"analytics", "analysis", "analisis", "analyst"}),
    frozenset({"product", "produk", "roadmap", "prd"}),
    frozenset({"financial", "finance", "keuangan", "accounting", "akuntansi"}),
    frozenset({"tax", "pajak", "reconciliation", "rekonsiliasi"}),
    frozenset({"marketing", "pemasaran", "campaign", "kampanye", "gtm", "go-to-market"}),
    frozenset({"design", "desain", "figma", "ui", "ux", "wireframe", "prototype"}),
)


def _whole_term_present(term: str, text_lower: str) -> bool:
    return bool(
        re.search(
            rf"(?<![a-z0-9+#/.-]){re.escape(term)}(?![a-z0-9+#/-]|\.[a-z0-9])",
            text_lower,
        )
    )


def detect_tools_in_text(text: str) -> list[str]:
    """Detect specific tools/technologies accurately without false positives like 'go-to-market'."""
    raw = text or ""
    low = raw.lower()
    found: list[str] = []
    for tool in KNOWN_TOOLS:
        if _whole_term_present(tool, low):
            found.append(tool)
    # Match Go (programming language) ONLY when capitalized as standalone 'Go' not in 'Go-to-market'
    # or paired with programming context, never matching lowercase verb 'go'.
    if "golang" not in found:
        if re.search(
            r"(?<![A-Za-z0-9-])Go(?![A-Za-z0-9-])(?:\s*(?:language|lang|backend|services?|microservices?|/|,))",
            raw,
        ):
            found.append("golang")
    return found


def detect_domain_entities_in_text(text: str) -> list[str]:
    """Detect domain-agnostic standards, enterprise tools, and uppercase technical acronyms.

    Excludes tools already returned by `detect_tools_in_text` and strictly syntactic
    abbreviations (currencies, calendar quarters, legal suffixes, degrees).
    """
    raw = text or ""
    low = raw.lower()
    known_tech = set(detect_tools_in_text(raw))
    found: list[str] = []
    seen_low: set[str] = set(known_tech)

    def _add(label: str) -> None:
        key = re.sub(r"\s+", " ", label.strip().lower())
        if not key or key in seen_low:
            return
        seen_low.add(key)
        found.append(label.strip())

    # 1. Explicit regulatory / engineering standard codes (e.g. ISO 9001, SOC 2, IFRS 16, S/4HANA)
    for m in _STANDARD_CODE_RE.finditer(raw):
        _add(re.sub(r"\s+", " ", m.group(0).strip().upper()))

    # 2. Cross-domain enterprise, manufacturing, clinical & finance platforms
    for ent in KNOWN_DOMAIN_ENTITIES:
        if _whole_term_present(ent, low):
            _add(ent)

    # 3. Domain-agnostic uppercase acronyms (e.g. SCADA, PLC, HIPAA, FMEA, CAPA, OEE, CNC, ERP)
    for m in _ACRONYM_TOKEN_RE.finditer(raw):
        tok = m.group(1)
        if tok in _SAFE_NON_CLAIM_ACRONYMS:
            continue
        if len(tok) > 12:
            continue
        # Skip if covered as part of an already detected standard code (e.g. ISO in ISO 9001)
        tok_low = tok.lower()
        if any(tok_low in existing.split() for existing in seen_low):
            continue
        _add(tok)

    return found


def entity_matches_source(entity: str, source_lower: str) -> bool:
    """Return True if a domain entity/acronym is grounded in source text (directly or via bilingual expansion)."""
    ent_low = re.sub(r"\s+", " ", (entity or "").strip().lower())
    if not ent_low:
        return True
    if term_matches(ent_low, source_lower):
        return True
    # Allow compact vs spaced standard codes (e.g. "iso 9001" <-> "iso9001")
    compact = ent_low.replace(" ", "")
    if compact != ent_low and _whole_term_present(compact, source_lower):
        return True
    # Allow bilingual acronym <-> full-phrase equivalence
    expansions = ACRONYM_EXPANSIONS.get(ent_low, ())
    if any(exp in source_lower for exp in expansions):
        return True
    # Allow compound slash acronyms like QA/QC if every constituent is grounded
    if "/" in ent_low:
        parts = [p.strip() for p in ent_low.split("/") if p.strip()]
        if parts and all(entity_matches_source(p, source_lower) for p in parts):
            return True
    return False


def extract_tokens(text: str) -> list[str]:
    raw = re.findall(r"[a-z0-9+#./-]+", (text or "").lower())
    seen: set[str] = set()
    out: list[str] = []
    for tok in raw:
        cleaned = tok.strip(".,;:/-")
        if len(cleaned) <= 1 or cleaned in STOPWORDS or cleaned.isdigit():
            continue
        if cleaned not in seen:
            seen.add(cleaned)
            out.append(cleaned)
    return out


def term_matches(term: str, haystack_lower: str) -> bool:
    candidates: set[str] = {term}
    if len(term) > 3 and term.endswith("s") and not term.endswith("ss"):
        candidates.add(term[:-1])
    else:
        candidates.add(f"{term}s")
    for group in SYNONYM_GROUPS:
        if term in group or (candidates & group):
            candidates |= group
    return any(_whole_term_present(c, haystack_lower) for c in candidates)


@dataclass(frozen=True)
class RequirementItem:
    id: str
    text: str
    tools: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "text": self.text, "tools": list(self.tools)}


def parse_job_description(jd_text: str) -> dict[str, Any]:
    """Parse raw job description text into structured requirement items and detected tools."""
    raw = (jd_text or "").strip()
    tools = detect_tools_in_text(raw)
    domain_entities = detect_domain_entities_in_text(raw)
    combined_tools = list(dict.fromkeys(tools + [e.lower() for e in domain_entities]))
    reqs: list[RequirementItem] = []
    seen: set[str] = set()

    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        is_bullet = bool(re.match(r"^(?:[-*•]+|\d+[.)])\s+", stripped))
        cleaned = re.sub(r"^(?:[-*•]+|\d+[.)])\s+", "", stripped).strip()
        if len(cleaned) < 12 or (cleaned.endswith(":") and len(cleaned) < 60):
            continue
        line_tools = list(
            dict.fromkeys(
                detect_tools_in_text(cleaned)
                + [e.lower() for e in detect_domain_entities_in_text(cleaned)]
            )
        )
        if is_bullet or line_tools:
            norm = re.sub(r"\s+", " ", cleaned.lower())
            if norm in seen:
                continue
            seen.add(norm)
            reqs.append(
                RequirementItem(
                    id=f"req-{len(reqs) + 1}",
                    text=cleaned,
                    tools=line_tools,
                )
            )

    if not reqs and raw:
        first = next((ln.strip() for ln in raw.splitlines() if ln.strip()), raw[:160])
        reqs.append(RequirementItem(id="req-1", text=first[:200], tools=combined_tools))

    return {
        "detected_tools": combined_tools,
        "requirements": [r.to_dict() for r in reqs],
    }


def analyze_job_gap(
    profile: Profile,
    jd_text: str,
    *,
    max_questions: int = 3,
) -> dict[str, Any]:
    """Classify each JD requirement as direct, transferable, or gap against Master Profile Vault."""
    parsed = parse_job_description(jd_text)
    requirements = parsed["requirements"]

    # Build searchable evidence pools: direct (work experience) vs transferable (projects/leadership/skills)
    direct_pool: list[tuple[str, str, str, str]] = []  # (ev_id, parent_label, text, caution)
    for exp in profile.experience:
        parent = f"{exp.role} @ {exp.organization}"
        for ev in exp.evidence:
            if ev.confirmed:
                direct_pool.append((ev.id, parent, f"{ev.text} {exp.role} {exp.organization}", ev.caution or exp.caution))

    transferable_pool: list[tuple[str, str, str, str]] = []
    for proj in profile.projects:
        parent = f"Project: {proj.name} ({proj.status})"
        for ev in proj.evidence:
            if ev.confirmed:
                transferable_pool.append((ev.id, parent, f"{ev.text} {proj.name} {proj.project_type}", ev.caution or proj.caution))
    for lead in profile.leadership:
        parent = f"Leadership: {lead.role} @ {lead.organization}"
        for ev in lead.evidence:
            if ev.confirmed:
                transferable_pool.append((ev.id, parent, f"{ev.text} {lead.role} {lead.organization}", ev.caution or lead.caution))

    skills_text = " ".join(profile.skills.all_confirmed_skills()).lower()
    conditional_lower = [c.lower() for c in profile.skills.conditional]

    mappings: list[dict[str, Any]] = []
    direct_count = 0
    transferable_count = 0
    gap_count = 0

    for req in requirements:
        req_tokens = extract_tokens(req["text"])
        req_tools = req["tools"]

        def _score_pool(pool: list[tuple[str, str, str, str]]) -> list[dict[str, Any]]:
            hits_list: list[tuple[int, dict[str, Any]]] = []
            for ev_id, parent, hay, caution in pool:
                hay_low = hay.lower()
                tool_hits = sum(2 for t in req_tools if entity_matches_source(t, hay_low))
                tok_hits = sum(1 for tok in req_tokens if term_matches(tok, hay_low))
                score = tool_hits + tok_hits
                if score > 0:
                    hits_list.append(
                        (
                            score,
                            {
                                "evidence_id": ev_id,
                                "source_label": parent,
                                "caution": caution,
                                "score": score,
                            },
                        )
                    )
            hits_list.sort(key=lambda x: x[0], reverse=True)
            return [item for _, item in hits_list[:2]]

        direct_hits = _score_pool(direct_pool)
        trans_hits = _score_pool(transferable_pool)
        skill_hit = any(entity_matches_source(t, skills_text) for t in req_tools) if req_tools else False
        cond_hit = any(
            any(entity_matches_source(t, c) for t in req_tools) for c in conditional_lower
        ) if req_tools else False

        # Determine 3-tier classification
        # If JD lists specific tools, require at least one tool match or >=2 token hits for direct.
        has_strong_direct = bool(direct_hits) and (
            (not req_tools and direct_hits[0]["score"] >= 2)
            or (bool(req_tools) and direct_hits[0]["score"] >= 2)
        )
        has_trans = bool(trans_hits) or skill_hit or cond_hit

        if has_strong_direct:
            tier = "direct"
            direct_count += 1
            note = "Supported directly by confirmed work experience."
        elif has_trans:
            tier = "transferable"
            transferable_count += 1
            note = (
                "Supported via project, leadership, or conditional skill; "
                "frame with honest context (do not equate to full-time tenure)."
            )
        else:
            tier = "gap"
            gap_count += 1
            note = "No confirmed evidence in Master Profile Vault yet."

        mappings.append(
            {
                "requirement_id": req["id"],
                "requirement": req["text"],
                "tools": req_tools,
                "tier": tier,
                "direct_evidence": direct_hits,
                "transferable_evidence": trans_hits,
                "note": note,
            }
        )

    # Build concise, skippable clarification questions for gaps & transferable items
    questions: list[dict[str, Any]] = []
    for m in mappings:
        if len(questions) >= max_questions:
            break
        if m["tier"] == "gap":
            questions.append(
                {
                    "question_id": f"q-{len(questions) + 1}",
                    "requirement_id": m["requirement_id"],
                    "tier": "gap",
                    "prompt": (
                        f"JD asks for '{m['requirement']}', which is not yet in your profile. "
                        "Do you have real work, project, or coursework evidence for this? "
                        "(Answer with specifics, or skip to omit cleanly.)"
                    ),
                    "skippable": True,
                }
            )
    for m in mappings:
        if len(questions) >= max_questions:
            break
        if m["tier"] == "transferable":
            questions.append(
                {
                    "question_id": f"q-{len(questions) + 1}",
                    "requirement_id": m["requirement_id"],
                    "tier": "transferable",
                    "prompt": (
                        f"For '{m['requirement']}', we only have transferable/project evidence. "
                        "Do you have additional production or full-time examples to add, or "
                        "should we frame the existing project honestly? (Skip to keep as-is.)"
                    ),
                    "skippable": True,
                }
            )

    # Identify JD tools missing from profile skills + evidence
    all_profile_text = " ".join(
        [skills_text]
        + [ev.text.lower() for _, _, ev in profile.all_evidence_index().values() if ev.confirmed]
    )
    missing_tools = [t for t in parsed["detected_tools"] if not entity_matches_source(t, all_profile_text)]

    return {
        "detected_tools": parsed["detected_tools"],
        "missing_tools": missing_tools,
        "summary": {
            "total_requirements": len(mappings),
            "direct": direct_count,
            "transferable": transferable_count,
            "gap": gap_count,
        },
        "mappings": mappings,
        "clarification_questions": questions,
        "active_cautions": [
            {"entry_id": e.id, "label": f"{e.role} @ {e.organization}", "caution": e.caution}
            for e in (*profile.experience, *profile.leadership)
            if e.caution
        ]
        + [
            {"entry_id": p.id, "label": f"Project: {p.name}", "caution": p.caution}
            for p in profile.projects
            if p.caution
        ],
    }
