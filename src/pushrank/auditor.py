"""Deterministic Anti-Overclaim Audit Gate (8 Locks + Hireability Quality Lint)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from pushrank.matcher import (
    detect_domain_entities_in_text,
    detect_tools_in_text,
    entity_matches_source,
    term_matches,
)
from pushrank.schema import Profile, ResumeSpec, SelectedRoleBlock

_METRIC_RE = re.compile(
    r"(?i)"
    r"(?:(?:USD|IDR|EUR|GBP|SGD|Rp)\s*|[$\u20ac\u00a3\u00a5])?"
    r"\d+(?:[.,]\d+)*"
    r"(?:\s*(?:%|percent|persen|x\b|k\b|m\b|b\b|jt\b|rb\b|million\b|billion\b|thousand\b|juta\b|ribu\b|\+))?"
)

_MAGNITUDE_MULT: dict[str, float] = {
    "k": 1_000.0,
    "thousand": 1_000.0,
    "rb": 1_000.0,
    "ribu": 1_000.0,
    "m": 1_000_000.0,
    "million": 1_000_000.0,
    "jt": 1_000_000.0,
    "juta": 1_000_000.0,
    "b": 1_000_000_000.0,
    "billion": 1_000_000_000.0,
}

_ESCALATION_VERBS: tuple[str, ...] = (
    "led",
    "lead",
    "leading",
    "managed",
    "managing",
    "directed",
    "spearheaded",
    "spearheading",
    "headed",
    "supervised",
    "founded",
    "architected",
    "owned",
    "orchestrated",
    "pioneered",
    "championed",
    "drove",
    "established",
    "oversaw",
    "memimpin",
    "mengelola",
    "mengarahkan",
    "merintis",
)

_SUPPORTIVE_MARKERS: tuple[str, ...] = (
    "membantu",
    "dibantu",
    "ikut",
    "berpartisipasi",
    "mendukung",
    "assisted",
    "helped",
    "supported",
    "participated",
    "contributed",
    "intern",
    "magang",
)

_LEADERSHIP_MARKERS: tuple[str, ...] = (
    "led",
    "lead",
    "leader",
    "managed",
    "manager",
    "directed",
    "director",
    "spearheaded",
    "head",
    "headed",
    "supervised",
    "founded",
    "founder",
    "architected",
    "architect",
    "owned",
    "owner",
    "orchestrated",
    "principal",
    "staff",
    "chief",
    "vp",
    "cto",
    "ceo",
    "memimpin",
    "ketua",
    "mengelola",
    "coordinated",
    "coordinator",
)

_GROWTH_OUTCOME_VERBS: tuple[str, ...] = (
    "grew",
    "increased",
    "boosted",
    "expanded",
    "scaled",
    "drove",
    "accelerated",
    "meningkatkan",
    "menumbuhkan",
)

_SCOPE_ONLY_MARKERS: tuple[str, ...] = (
    "served",
    "melayani",
    "audience",
    "audiens",
    "platform",
    "channel",
    "kanal",
    "scope",
    "cakupan",
)

_PRODUCTION_LAUNCH_RE = re.compile(
    r"(?i)\b(launched\s+commercially|commercial\s+launch|production\s+deployment|"
    r"deployed\s+in\s+production|clinical\s+deployment|live\s+in\s+production)\b"
)

_PLACEHOLDER_RE = re.compile(
    r"\[(?:Full Name|Email|Phone|Company|Organization|Role|Dates|TBD|TODO|Insert[^\]]*)\]"
    r"|\bTBD\b|\bTODO\b",
    flags=re.IGNORECASE,
)

# Metric context domains (bilingual EN/ID) to catch unit/domain swaps like "12 unit tests" -> "12 microservices"
_METRIC_CONTEXT_DOMAINS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "time_short",
        (
            "ms",
            "millisecond",
            "milliseconds",
            "sec",
            "secs",
            "second",
            "seconds",
            "detik",
            "min",
            "mins",
            "minute",
            "minutes",
            "menit",
            "hr",
            "hrs",
            "hour",
            "hours",
            "jam",
        ),
    ),
    (
        "time_long",
        (
            "day",
            "days",
            "hari",
            "week",
            "weeks",
            "minggu",
            "month",
            "months",
            "bulan",
            "year",
            "years",
            "tahun",
        ),
    ),
    (
        "test_qa",
        (
            "test",
            "tests",
            "suite",
            "suites",
            "pengujian",
            "testcase",
            "testcases",
            "case",
            "cases",
            "check",
            "checks",
        ),
    ),
    (
        "service_system",
        (
            "service",
            "services",
            "microservice",
            "microservices",
            "layanan",
            "server",
            "servers",
            "cluster",
            "clusters",
            "node",
            "nodes",
            "database",
            "databases",
            "instance",
            "instances",
            "container",
            "containers",
        ),
    ),
    (
        "people_org",
        (
            "person",
            "people",
            "orang",
            "engineer",
            "engineers",
            "developer",
            "developers",
            "member",
            "members",
            "anggota",
            "organizer",
            "organizers",
            "staff",
            "karyawan",
            "employee",
            "employees",
            "attendee",
            "attendees",
            "peserta",
            "participant",
            "participants",
            "user",
            "users",
            "pengguna",
            "customer",
            "customers",
            "client",
            "clients",
            "pelanggan",
            "vendor",
            "vendors",
            "partner",
            "partners",
            "mitra",
            "student",
            "students",
            "mahasiswa",
            "team",
            "teams",
            "tim",
            "patient",
            "patients",
            "pasien",
        ),
    ),
    (
        "volume_records",
        (
            "row",
            "rows",
            "baris",
            "record",
            "records",
            "transaction",
            "transactions",
            "transaksi",
            "request",
            "requests",
            "event",
            "events",
            "acara",
            "document",
            "documents",
            "dokumen",
            "ticket",
            "tickets",
            "report",
            "reports",
            "laporan",
            "presentation",
            "presentations",
            "presentasi",
            "template",
            "templates",
            "workshop",
            "workshops",
            "shipment",
            "shipments",
            "order",
            "orders",
            "invoice",
            "invoices",
            "claim",
            "claims",
            "batch",
            "batches",
            "endpoint",
            "endpoints",
        ),
    ),
    (
        "industrial_physical",
        (
            "line",
            "lines",
            "lini",
            "plant",
            "plants",
            "pabrik",
            "factory",
            "factories",
            "machine",
            "machines",
            "mesin",
            "sku",
            "skus",
            "warehouse",
            "warehouses",
            "gudang",
            "pallet",
            "pallets",
            "ton",
            "tons",
            "kg",
            "kilogram",
            "liter",
            "liters",
            "mw",
            "kw",
        ),
    ),
    (
        "financial",
        (
            "dollar",
            "dollars",
            "rupiah",
            "revenue",
            "pendapatan",
            "budget",
            "anggaran",
            "cost",
            "costs",
            "biaya",
            "savings",
            "sales",
            "penjualan",
            "arr",
            "mrr",
            "gmv",
            "profit",
        ),
    ),
)

# High-risk prestige & commercial-scale qualifiers that LLMs frequently fabricate
_PRESTIGE_QUALIFIERS: dict[str, tuple[str, ...]] = {
    "fortune 500": ("fortune 500",),
    "fortune 100": ("fortune 100",),
    "tier-1": ("tier-1", "tier 1"),
    "tier 1": ("tier-1", "tier 1"),
    "enterprise-wide": ("enterprise-wide", "enterprise wide", "skala enterprise"),
    "global enterprise": ("global enterprise", "enterprise global"),
    "multinational": ("multinational", "multinasional"),
    "c-suite": ("c-suite", "c suite", "direksi"),
    "board-level": ("board-level", "board level", "dewan direksi"),
    "executive board": ("executive board", "dewan direksi"),
    "banking clients": ("banking", "perbankan", "bank"),
    "government clients": ("government", "pemerintah", "kementerian"),
    "nationwide": ("nationwide", "nasional", "seluruh indonesia"),
    "million-dollar": ("million-dollar", "million dollar", "jutaan dolar"),
    "multi-million": ("multi-million", "multi million", "jutaan dolar"),
    "zero-downtime": ("zero-downtime", "zero downtime", "tanpa downtime"),
    "patent-pending": ("patent-pending", "patent", "paten"),
    "award-winning": ("award-winning", "award", "penghargaan", "juara"),
    "industry-leading": ("industry-leading",),
    "mission-critical": ("mission-critical", "mission critical"),
}

_INTERNAL_SCOPE_MARKERS: tuple[str, ...] = (
    "internal",
    "campus",
    "kampus",
    "academic",
    "akademik",
    "student",
    "mahasiswa",
    "synthetic",
    "sintetis",
    "coursework",
    "tugas kuliah",
    "tim operasional",
    "tim internal",
)

_EXTERNAL_COMMERCIAL_MARKERS: tuple[str, ...] = (
    "customer",
    "pelanggan",
    "client",
    "klien",
    "commercial",
    "komersial",
    "paying",
    "berbayar",
    "enterprise",
    "b2b",
    "b2c",
    "public",
    "publik",
    "external",
    "eksternal",
)

_EXTERNAL_AUDIENCE_CLAIMS: tuple[str, ...] = (
    "customer-facing",
    "paying customers",
    "enterprise clients",
    "commercial clients",
    "b2b clients",
    "b2c users",
    "public production",
)

_WEAK_OPENING_CLICHES: tuple[str, ...] = (
    "responsible for",
    "duties included",
    "tasked with",
    "worked on",
    "helped with",
    "bertanggung jawab atas",
)

_STANDARD_NUMBER_RE = re.compile(
    r"\b(?:ISO|SOC|IEC|ASTM|IFRS)\s*\d{1,5}(?:-\d+)?\b",
    flags=re.IGNORECASE,
)


@dataclass(frozen=True)
class AuditViolation:
    code: str
    severity: str  # "error" (blocks build) | "warning" (shown to human)
    location: str
    message: str
    source_quote: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = {
            "code": self.code,
            "severity": self.severity,
            "location": self.location,
            "message": self.message,
        }
        if self.source_quote:
            d["source_quote"] = self.source_quote
        return d


@dataclass(frozen=True)
class ProvenanceRow:
    section: str
    entry_label: str
    bullet_text: str
    evidence_ids: list[str]
    source_quotes: list[str]
    cautions: list[str]
    passed: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "section": self.section,
            "entry_label": self.entry_label,
            "bullet_text": self.bullet_text,
            "evidence_ids": list(self.evidence_ids),
            "source_quotes": list(self.source_quotes),
            "cautions": list(self.cautions),
            "passed": self.passed,
        }


@dataclass(frozen=True)
class AuditReport:
    passed: bool
    errors: list[AuditViolation] = field(default_factory=list)
    warnings: list[AuditViolation] = field(default_factory=list)
    provenance: list[ProvenanceRow] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "errors": [e.to_dict() for e in self.errors],
            "warnings": [w.to_dict() for w in self.warnings],
            "provenance": [p.to_dict() for p in self.provenance],
        }


def _word_present(word: str, text_lower: str) -> bool:
    return bool(re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", text_lower))


def _normalize_metric(raw: str) -> tuple[str, float | None, str]:
    cleaned = raw.strip()
    low = cleaned.lower()
    unit = "number"
    if "%" in low or "percent" in low or "persen" in low:
        unit = "percent"
    elif re.search(r"x\s*$", low):
        unit = "multiplier"
    elif any(
        low.startswith(p)
        for p in ("$", "\u20ac", "\u00a3", "\u00a5", "usd", "idr", "eur", "gbp", "sgd", "rp")
    ):
        unit = "currency"

    m = re.search(r"\d+(?:[.,]\d+)*", low)
    if not m:
        return cleaned, None, unit
    num_str = m.group(0)
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", num_str):
        num_str = num_str.replace(",", "")
    else:
        num_str = num_str.replace(",", ".")
    try:
        val = float(num_str)
    except ValueError:
        return cleaned, None, unit

    suf = re.search(r"(k|m|b|jt|rb|million|billion|thousand|juta|ribu)\s*$", low)
    if suf:
        val *= _MAGNITUDE_MULT[suf.group(1)]
    return cleaned, val, unit


def extract_metrics(text: str) -> list[tuple[str, float | None, str]]:
    out: list[tuple[str, float | None, str]] = []
    for raw, val, unit, _ctx in extract_metrics_with_context(text):
        out.append((raw, val, unit))
    return out


def _classify_metric_context(text: str, start: int, end: int, unit: str) -> str:
    if unit == "currency":
        return "financial"
    if unit in ("percent", "multiplier"):
        return ""
    # Inspect tight adjacent window (2 words before, 3 words after) to bind metric to its subject
    left_words = re.findall(r"[a-z]+", text[:start].lower())[-2:]
    right_words = re.findall(r"[a-z]+", text[end:].lower())[:3]
    # Prioritize right-hand noun (e.g. "12 microservices", "2 seconds"), then left-hand context
    for word in right_words + list(reversed(left_words)):
        for domain, keywords in _METRIC_CONTEXT_DOMAINS:
            if word in keywords:
                return domain
    return ""


def extract_metrics_with_context(text: str) -> list[tuple[str, float | None, str, str]]:
    """Extract (raw, normalized_value, unit, context_domain) while ignoring standard-code numbers (e.g. ISO 9001)."""
    src = text or ""
    excluded_spans: list[tuple[int, int]] = [
        (m.start(), m.end()) for m in _STANDARD_NUMBER_RE.finditer(src)
    ]
    out: list[tuple[str, float | None, str, str]] = []
    for m in _METRIC_RE.finditer(src):
        if any(s <= m.start() and m.end() <= e for s, e in excluded_spans):
            continue
        raw = m.group(0).strip()
        if raw:
            cleaned, val, unit = _normalize_metric(raw)
            ctx = _classify_metric_context(src, m.start(), m.end(), unit)
            out.append((cleaned, val, unit, ctx))
    return out


def _metric_match_status(
    metric: tuple[str, float | None, str, str],
    evidence_metrics: list[tuple[str, float | None, str, str]],
) -> str:
    """Return 'ok', 'context_mismatch', or 'missing'."""
    raw, val, unit, ctx = metric
    value_matched = False
    for ev_raw, ev_val, ev_unit, ev_ctx in evidence_metrics:
        same_val = False
        if raw.lower() == ev_raw.lower():
            same_val = True
        elif val is not None and ev_val is not None and val == ev_val:
            if unit in ("percent", "multiplier") or ev_unit in ("percent", "multiplier"):
                if unit == ev_unit:
                    same_val = True
            else:
                same_val = True
        if not same_val:
            continue
        value_matched = True
        if not ctx or not ev_ctx or ctx == ev_ctx:
            return "ok"
    return "context_mismatch" if value_matched else "missing"


def _check_excluded(text: str, excluded: list[str], overrides: set[str]) -> str | None:
    low = text.lower()
    for ex in excluded:
        ex_low = ex.lower()
        if ex_low and ex_low in low and ex_low not in overrides:
            return ex
    return None


def _check_expiry(expires: str, today: date) -> bool:
    """Return True if expires (YYYY-MM or YYYY-MM-DD) is strictly in the past."""
    cleaned = (expires or "").strip()
    if not cleaned:
        return False
    m = re.match(r"^(\d{4})-(\d{2})(?:-(\d{2}))?$", cleaned)
    if not m:
        return False
    year, month = int(m.group(1)), int(m.group(2))
    day = int(m.group(3)) if m.group(3) else 28
    try:
        return date(year, month, min(day, 28)) < today
    except ValueError:
        return False


def audit_resume_spec(
    profile: Profile,
    spec: ResumeSpec,
    *,
    today: date | None = None,
) -> AuditReport:
    """Run deterministic anti-overclaim checks on a ResumeSpec against the Master Profile Vault."""
    ref_today = today or date.today()
    errors: list[AuditViolation] = []
    warnings: list[AuditViolation] = []
    provenance: list[ProvenanceRow] = []

    ev_index = profile.all_evidence_index()
    exp_by_id = {e.id: e for e in profile.experience}
    lead_by_id = {e.id: e for e in profile.leadership}
    proj_by_id = {p.id: p for p in profile.projects}
    edu_by_id = {e.id: e for e in profile.education}
    honor_by_id = {h.id: h for h in profile.honors}
    cred_by_id = {c.id: c for c in profile.credentials}

    overrides = {x.lower() for x in spec.override_excluded}
    excluded = profile.preferences.excluded

    # Allowed skills corpus (confirmed profile skills + all confirmed evidence text)
    profile_skills_corpus = " ".join(profile.skills.all_confirmed_skills()).lower()

    # The gate has 8 blocking locks:
    #   L1 Identity & Traceability   L2 Context-Aware Metric   L3 Unlisted-Tool & Skill
    #   L4 Domain Entity & Standard  L5 Role-Escalation        L6 Scope-vs-Outcome
    #   L7 Project Status & Prestige (7a/7b)                    L8 Exclusion & Placeholder
    # Hireability lints, expiry and caution notes are non-blocking warnings.

    # 1. Lock 8 (placeholder): identity & summary
    if _PLACEHOLDER_RE.search(profile.identity.full_name) or _PLACEHOLDER_RE.search(
        profile.identity.email
    ):
        errors.append(
            AuditViolation(
                code="placeholder_detected",
                severity="error",
                location="identity",
                message="Profile identity still contains placeholder brackets or TBD/TODO.",
            )
        )
    if spec.summary and _PLACEHOLDER_RE.search(spec.summary):
        errors.append(
            AuditViolation(
                code="placeholder_detected",
                severity="error",
                location="summary",
                message="Resume summary still contains placeholder text.",
            )
        )
    # Lock 8 (exclusion): summary
    if spec.summary:
        ex_hit = _check_excluded(spec.summary, excluded, overrides)
        if ex_hit:
            errors.append(
                AuditViolation(
                    code="excluded_item_used",
                    severity="error",
                    location="summary",
                    message=f"Summary mentions excluded item '{ex_hit}' without explicit override.",
                )
            )

    # 2. Locks 3 & 4: validate skills in spec against Master Profile (no invented tools or domain entities)
    entry_meta_corpus = [
        f"{e.role} {e.organization}".lower() for e in (*profile.experience, *profile.leadership)
    ] + [f"{p.name} {p.project_type}".lower() for p in profile.projects]
    all_confirmed_text = " ".join(
        [profile_skills_corpus]
        + entry_meta_corpus
        + [ev.text.lower() for _, _, ev in ev_index.values() if ev.confirmed]
    )
    for cat, items in spec.skills.items():
        for skill_item in items:
            for tool in detect_tools_in_text(skill_item):
                if not term_matches(tool, all_confirmed_text):
                    errors.append(
                        AuditViolation(
                            code="ungrounded_skill",
                            severity="error",
                            location=f"skills.{cat}",
                            message=(
                                f"Tool/skill '{tool}' in skills.{cat} is not backed by "
                                "your Master Profile Vault."
                            ),
                        )
                    )
            for entity in detect_domain_entities_in_text(skill_item):
                if not entity_matches_source(entity, all_confirmed_text):
                    errors.append(
                        AuditViolation(
                            code="ungrounded_domain_entity",
                            severity="error",
                            location=f"skills.{cat}",
                            message=(
                                f"Domain standard/entity '{entity}' in skills.{cat} is not backed by "
                                "your Master Profile Vault."
                            ),
                        )
                    )

    # 3. Lock 1: validate Education / Honors / Credentials IDs (Identity Lock)
    for edu_id in spec.education_ids:
        if edu_id not in edu_by_id:
            errors.append(
                AuditViolation(
                    code="unknown_entry_id",
                    severity="error",
                    location=f"education.{edu_id}",
                    message=f"Education entry '{edu_id}' does not exist in Master Profile Vault.",
                )
            )
    for hid in spec.honor_ids:
        if hid not in honor_by_id:
            errors.append(
                AuditViolation(
                    code="unknown_entry_id",
                    severity="error",
                    location=f"honors.{hid}",
                    message=f"Honor entry '{hid}' does not exist in Master Profile Vault.",
                )
            )
    for cid in spec.credential_ids:
        cred = cred_by_id.get(cid)
        if cred is None:
            errors.append(
                AuditViolation(
                    code="unknown_entry_id",
                    severity="error",
                    location=f"credentials.{cid}",
                    message=f"Credential '{cid}' does not exist in Master Profile Vault.",
                )
            )
        elif _check_expiry(cred.expires, ref_today):
            warnings.append(
                AuditViolation(
                    code="expired_credential",
                    severity="warning",
                    location=f"credentials.{cid}",
                    message=(
                        f"Credential '{cred.name}' expired on {cred.expires}. "
                        "Verify active status or mark expiration clearly."
                    ),
                )
            )

    # 4. Audit Experience, Leadership, and Project blocks
    def _audit_blocks(
        section_name: str,
        blocks: list[SelectedRoleBlock],
        registry: dict[str, Any],
    ) -> None:
        for block in blocks:
            entry = registry.get(block.entry_id)
            if entry is None:
                errors.append(
                    AuditViolation(
                        code="unknown_entry_id",
                        severity="error",
                        location=f"{section_name}.{block.entry_id}",
                        message=(
                            f"Entry '{block.entry_id}' in '{section_name}' does not exist "
                            "in Master Profile Vault (Identity Lock)."
                        ),
                    )
                )
                continue

            entry_label = (
                f"{entry.name}"
                if section_name == "projects"
                else f"{entry.role} @ {entry.organization}"
            )

            # Lock 8 (exclusion): whole entry
            ex_hit = _check_excluded(entry_label, excluded, overrides)
            if ex_hit:
                errors.append(
                    AuditViolation(
                        code="excluded_item_used",
                        severity="error",
                        location=f"{section_name}.{block.entry_id}",
                        message=(
                            f"Entry '{entry_label}' matches excluded rule '{ex_hit}'. "
                            "Remove it or add to override_excluded explicitly."
                        ),
                    )
                )

            if not block.bullets:
                warnings.append(
                    AuditViolation(
                        code="empty_section_bullets",
                        severity="warning",
                        location=f"{section_name}.{block.entry_id}",
                        message=f"Entry '{entry_label}' has no bullets selected.",
                    )
                )

            opener_counts: dict[str, int] = {}

            for b_idx, bullet in enumerate(block.bullets, start=1):
                loc = f"{section_name}.{block.entry_id}.bullet[{b_idx}]"
                bullet_errors_before = len(errors)

                # Lock 8 (placeholder / exclusion): bullet text
                if _PLACEHOLDER_RE.search(bullet.text):
                    errors.append(
                        AuditViolation(
                            code="placeholder_detected",
                            severity="error",
                            location=loc,
                            message="Bullet contains unresolved placeholder text.",
                        )
                    )

                ex_b = _check_excluded(bullet.text, excluded, overrides)
                if ex_b:
                    errors.append(
                        AuditViolation(
                            code="excluded_item_used",
                            severity="error",
                            location=loc,
                            message=f"Bullet references excluded item '{ex_b}'.",
                        )
                    )

                # Lock 1: Identity & Traceability Lock
                if not bullet.evidence_ids:
                    errors.append(
                        AuditViolation(
                            code="missing_evidence_id",
                            severity="error",
                            location=loc,
                            message="Bullet must cite at least one confirmed evidence_id.",
                        )
                    )
                    provenance.append(
                        ProvenanceRow(
                            section=section_name,
                            entry_label=entry_label,
                            bullet_text=bullet.text,
                            evidence_ids=[],
                            source_quotes=[],
                            cautions=[],
                            passed=False,
                        )
                    )
                    continue

                cited_facts = []
                cited_quotes: list[str] = []
                cited_cautions: list[str] = []
                if getattr(entry, "caution", ""):
                    cited_cautions.append(entry.caution)

                for ev_id in bullet.evidence_ids:
                    hit = ev_index.get(ev_id)
                    if hit is None:
                        errors.append(
                            AuditViolation(
                                code="unknown_evidence_id",
                                severity="error",
                                location=loc,
                                message=f"Cited evidence '{ev_id}' does not exist in Vault.",
                            )
                        )
                        continue
                    _, _, fact = hit
                    if not fact.confirmed:
                        errors.append(
                            AuditViolation(
                                code="unconfirmed_evidence",
                                severity="error",
                                location=loc,
                                message=(
                                    f"Cited evidence '{ev_id}' is not confirmed by user."
                                ),
                                source_quote=fact.text,
                            )
                        )
                        continue
                    cited_facts.append(fact)
                    cited_quotes.append(fact.text)
                    if fact.caution and fact.caution not in cited_cautions:
                        cited_cautions.append(fact.caution)

                if not cited_facts:
                    provenance.append(
                        ProvenanceRow(
                            section=section_name,
                            entry_label=entry_label,
                            bullet_text=bullet.text,
                            evidence_ids=bullet.evidence_ids,
                            source_quotes=cited_quotes,
                            cautions=cited_cautions,
                            passed=False,
                        )
                    )
                    continue

                source_corpus = " ".join(
                    cited_quotes
                    + [
                        entry_label,
                        getattr(entry, "project_type", ""),
                    ]
                )
                source_lower = source_corpus.lower()
                bullet_lower = bullet.text.lower()

                # Lock 2: Context/Unit-Aware Metric Lock
                ev_metrics = extract_metrics_with_context(source_corpus)
                for metric in extract_metrics_with_context(bullet.text):
                    m_status = _metric_match_status(metric, ev_metrics)
                    if m_status == "missing":
                        errors.append(
                            AuditViolation(
                                code="ungrounded_metric",
                                severity="error",
                                location=loc,
                                message=(
                                    f"Metric '{metric[0]}' in bullet is not present in "
                                    f"cited evidence ({', '.join(bullet.evidence_ids)})."
                                ),
                                source_quote=cited_quotes[0],
                            )
                        )
                    elif m_status == "context_mismatch":
                        errors.append(
                            AuditViolation(
                                code="metric_context_mismatch",
                                severity="error",
                                location=loc,
                                message=(
                                    f"Metric '{metric[0]}' matches a number in evidence, but its "
                                    f"measurement domain ('{metric[3]}') contradicts cited evidence "
                                    f"({', '.join(bullet.evidence_ids)})."
                                ),
                                source_quote=cited_quotes[0],
                            )
                        )

                # Lock 3: Unlisted-Tool / Tech-Invention Guard
                for tool in detect_tools_in_text(bullet.text):
                    if not term_matches(tool, source_lower):
                        errors.append(
                            AuditViolation(
                                code="ungrounded_tool",
                                severity="error",
                                location=loc,
                                message=(
                                    f"Tool/technology '{tool}' is not present in cited "
                                    f"evidence ({', '.join(bullet.evidence_ids)})."
                                ),
                                source_quote=cited_quotes[0],
                            )
                        )

                # Lock 4: Domain-Agnostic Entity, Standard & Acronym Guard (ISO 9001, SCADA, HIPAA, IFRS, etc.)
                for entity in detect_domain_entities_in_text(bullet.text):
                    if not entity_matches_source(entity, source_lower):
                        errors.append(
                            AuditViolation(
                                code="ungrounded_domain_entity",
                                severity="error",
                                location=loc,
                                message=(
                                    f"Domain standard/entity '{entity}' is not present in cited "
                                    f"evidence ({', '.join(bullet.evidence_ids)})."
                                ),
                                source_quote=cited_quotes[0],
                            )
                        )

                # Lock 5: Role-Escalation Guard
                has_leadership_src = any(
                    _word_present(m, source_lower) for m in _LEADERSHIP_MARKERS
                )
                has_supportive_src = any(
                    _word_present(m, source_lower) for m in _SUPPORTIVE_MARKERS
                )
                if not has_leadership_src:
                    for verb in _ESCALATION_VERBS:
                        if _word_present(verb, bullet_lower):
                            errors.append(
                                AuditViolation(
                                    code=(
                                        "role_escalation_from_supportive"
                                        if has_supportive_src
                                        else "ungrounded_role_escalation"
                                    ),
                                    severity="error",
                                    location=loc,
                                    message=(
                                        f"Authority verb '{verb}' escalates beyond source "
                                        f"evidence '{cited_quotes[0]}'."
                                    ),
                                    source_quote=cited_quotes[0],
                                )
                            )
                            break

                # Lock 6: Scope-vs-Outcome Guard (e.g., 'served 500K users' != 'grew users to 500K')
                has_scope_src = any(_word_present(m, source_lower) for m in _SCOPE_ONLY_MARKERS)
                has_growth_src = any(_word_present(m, source_lower) for m in _GROWTH_OUTCOME_VERBS)
                if has_scope_src and not has_growth_src:
                    for gverb in _GROWTH_OUTCOME_VERBS:
                        if _word_present(gverb, bullet_lower):
                            errors.append(
                                AuditViolation(
                                    code="scope_to_outcome_escalation",
                                    severity="error",
                                    location=loc,
                                    message=(
                                        f"Growth/causality verb '{gverb}' turns platform scope "
                                        f"into unverified personal growth (source: '{cited_quotes[0]}')."
                                    ),
                                    source_quote=cited_quotes[0],
                                )
                            )
                            break

                # Lock 7a: Concept/Prototype -> Production Launch Guard (for projects)
                if section_name == "projects" and getattr(entry, "status", "production") in {
                    "concept",
                    "prototype",
                }:
                    if _PRODUCTION_LAUNCH_RE.search(bullet.text):
                        errors.append(
                            AuditViolation(
                                code="project_status_escalation",
                                severity="error",
                                location=loc,
                                message=(
                                    f"Project '{entry.name}' has status '{entry.status}'; "
                                    "cannot claim commercial or production launch."
                                ),
                                source_quote=cited_quotes[0],
                            )
                        )

                # Lock 7b: Prestige & Audience-Inversion Qualifier Guard
                for qualifier, src_equivalents in _PRESTIGE_QUALIFIERS.items():
                    if qualifier in bullet_lower and not any(
                        eq in source_lower for eq in src_equivalents
                    ):
                        errors.append(
                            AuditViolation(
                                code="ungrounded_claim_qualifier",
                                severity="error",
                                location=loc,
                                message=(
                                    f"Prestige/scale qualifier '{qualifier}' is not backed by "
                                    f"cited evidence ({', '.join(bullet.evidence_ids)})."
                                ),
                                source_quote=cited_quotes[0],
                            )
                        )
                        break

                has_internal_src = any(m in source_lower for m in _INTERNAL_SCOPE_MARKERS)
                has_external_src = any(m in source_lower for m in _EXTERNAL_COMMERCIAL_MARKERS)
                if has_internal_src and not has_external_src:
                    for ext_claim in _EXTERNAL_AUDIENCE_CLAIMS:
                        if ext_claim in bullet_lower:
                            errors.append(
                                AuditViolation(
                                    code="ungrounded_claim_qualifier",
                                    severity="error",
                                    location=loc,
                                    message=(
                                        f"External/commercial audience claim '{ext_claim}' contradicts "
                                        f"internal/academic source evidence ('{cited_quotes[0]}')."
                                    ),
                                    source_quote=cited_quotes[0],
                                )
                            )
                            break

                # Non-blocking Hireability & Readability Lints (never alters truth gate)
                stripped_bullet = bullet.text.strip()
                if any(bullet_lower.startswith(cliche) for cliche in _WEAK_OPENING_CLICHES):
                    warnings.append(
                        AuditViolation(
                            code="weak_opening_cliche",
                            severity="warning",
                            location=loc,
                            message=(
                                "Bullet opens with passive filler ('responsible for' / 'worked on'). "
                                "Prefer a direct, authority-accurate action verb."
                            ),
                            source_quote=cited_quotes[0],
                        )
                    )
                if len(stripped_bullet) > 220:
                    warnings.append(
                        AuditViolation(
                            code="bullet_too_long",
                            severity="warning",
                            location=loc,
                            message=(
                                f"Bullet is {len(stripped_bullet)} characters (>220). "
                                "Tighten to 1-2 lines for recruiter scannability."
                            ),
                        )
                    )
                elif len(stripped_bullet) < 28:
                    warnings.append(
                        AuditViolation(
                            code="bullet_too_short",
                            severity="warning",
                            location=loc,
                            message=(
                                f"Bullet is very short ({len(stripped_bullet)} chars); "
                                "consider adding concrete verified scope or method."
                            ),
                        )
                    )
                first_word_m = re.match(r"([a-z]+)", bullet_lower)
                if first_word_m:
                    opener = first_word_m.group(1)
                    opener_counts[opener] = opener_counts.get(opener, 0) + 1
                    if opener_counts[opener] == 3:
                        warnings.append(
                            AuditViolation(
                                code="duplicate_bullet_opener",
                                severity="warning",
                                location=f"{section_name}.{block.entry_id}",
                                message=(
                                    f"Entry '{entry_label}' starts 3+ bullets with '{opener}'. "
                                    "Vary action verbs without escalating authority."
                                ),
                            )
                        )

                # Surface explicit cautions as non-blocking reminders for human confirmation
                for c_text in cited_cautions:
                    warnings.append(
                        AuditViolation(
                            code="evidence_caution",
                            severity="warning",
                            location=loc,
                            message=f"Verify boundary: {c_text}",
                            source_quote=cited_quotes[0],
                        )
                    )

                bullet_passed = len(errors) == bullet_errors_before
                provenance.append(
                    ProvenanceRow(
                        section=section_name,
                        entry_label=entry_label,
                        bullet_text=bullet.text,
                        evidence_ids=bullet.evidence_ids,
                        source_quotes=cited_quotes,
                        cautions=cited_cautions,
                        passed=bullet_passed,
                    )
                )

    _audit_blocks("experience", spec.experience, exp_by_id)
    _audit_blocks("leadership", spec.leadership, lead_by_id)
    _audit_blocks("projects", spec.projects, proj_by_id)

    if not provenance:
        errors.append(
            AuditViolation(
                code="empty_resume_spec",
                severity="error",
                location="spec",
                message="Resume spec contains zero experience, leadership, or project bullets.",
            )
        )

    return AuditReport(
        passed=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        provenance=provenance,
    )
