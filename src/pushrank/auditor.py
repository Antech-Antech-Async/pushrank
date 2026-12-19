"""Deterministic Anti-Overclaim Audit Gate (Identity, Metric, Tool, Escalation, Exclusion Locks)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from pushrank.matcher import detect_tools_in_text, term_matches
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
    for m in _METRIC_RE.finditer(text or ""):
        raw = m.group(0).strip()
        if raw:
            out.append(_normalize_metric(raw))
    return out


def _metric_supported(
    metric: tuple[str, float | None, str],
    evidence_metrics: list[tuple[str, float | None, str]],
) -> bool:
    raw, val, unit = metric
    for ev_raw, ev_val, ev_unit in evidence_metrics:
        if raw.lower() == ev_raw.lower():
            return True
        if val is not None and ev_val is not None and val == ev_val:
            if unit in ("percent", "multiplier") or ev_unit in ("percent", "multiplier"):
                if unit == ev_unit:
                    return True
            else:
                return True
    return False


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

    # 1. Placeholder Lock on identity & summary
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

    # 2. Validate Skills in spec against Master Profile (no invented tools in Skills section)
    all_confirmed_text = " ".join(
        [profile_skills_corpus]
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

    # 3. Validate Education / Honors / Credentials IDs (Identity Lock)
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

            for b_idx, bullet in enumerate(block.bullets, start=1):
                loc = f"{section_name}.{block.entry_id}.bullet[{b_idx}]"
                bullet_errors_before = len(errors)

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

                # Traceability Lock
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

                # Metric Lock: every number/metric in bullet must appear in cited evidence
                ev_metrics = extract_metrics(source_corpus)
                for metric in extract_metrics(bullet.text):
                    if not _metric_supported(metric, ev_metrics):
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

                # Unlisted-Tool / Tech-Invention Guard (Fixes Probe 2!)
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

                # Role-Escalation Guard (broadened verbs, fixes Probe 2!)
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

                # Scope-vs-Outcome Guard (e.g., 'served 500K users' != 'grew users to 500K')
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

                # Concept/Prototype -> Production Launch Guard (for projects)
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
