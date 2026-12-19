"""Local Master Profile Vault (~/.pushrank/profile.json) with PII-safe LLM sanitization."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Any

from pushrank.schema import (
    SCHEMA_VERSION,
    Profile,
    SchemaError,
    load_json_file,
    parse_profile,
    write_json_atomic,
)

DEFAULT_VAULT_DIR = Path.home() / ".pushrank"
DEFAULT_PROFILE_PATH = DEFAULT_VAULT_DIR / "profile.json"


def resolve_profile_path(explicit_path: str | Path | None = None) -> Path:
    """Resolve active Master Profile path (CLI flag > PUSHRANK_PROFILE env > ~/.pushrank/profile.json)."""
    if explicit_path:
        return Path(explicit_path).expanduser()
    env_path = os.environ.get("PUSHRANK_PROFILE", "").strip()
    if env_path:
        return Path(env_path).expanduser()
    return DEFAULT_PROFILE_PATH


def load_vault(path: Path | None = None) -> Profile:
    target = resolve_profile_path(path)
    raw = load_json_file(target)
    return parse_profile(raw)


def save_vault(profile: Profile, path: Path | None = None) -> Path:
    target = resolve_profile_path(path)
    return write_json_atomic(target, profile.to_dict())


def build_synthetic_sample_profile() -> dict[str, Any]:
    """Return a 100% synthetic, realistic Master Profile for onboarding & testing (zero PII)."""
    today = date.today().isoformat()
    return {
        "schema_version": SCHEMA_VERSION,
        "snapshot_date": today,
        "identity": {
            "full_name": "Nadia Kusuma",
            "preferred_name": "Nadia",
            "location": "Jakarta, Indonesia",
            "email": "nadia.kusuma@example.com",
            "phone": "+62-812-0000-0000",
            "linkedin": "https://linkedin.com/in/nadia-kusuma-example",
            "portfolio": "https://nadia-example.dev",
            "github": "https://github.com/nadia-kusuma-example",
        },
        "positioning": (
            "Backend and Platform Engineer focused on reliable APIs, test automation, "
            "and cross-functional delivery across payment and developer tooling products."
        ),
        "education": [
            {
                "id": "edu-1",
                "institution": "Institut Teknologi Nusantara (Synthetic)",
                "program": "B.Sc. in Informatics Engineering",
                "period": "2019 -- 2023",
                "gpa": "3.78 / 4.00",
                "thesis": "Automated Schema Regression Testing for Payment Microservices",
                "degree_conferral": "2023-07",
                "source": "S1",
            }
        ],
        "experience": [
            {
                "id": "exp-1",
                "organization": "PT Pembayaran Contoh",
                "role": "Backend Engineer",
                "period": "Aug 2023 -- Present",
                "location": "Jakarta, Indonesia",
                "caution": (
                    "Assisted migration on PostgreSQL; do not escalate to 'led migration'. "
                    "Channel volume (500K monthly transactions) is platform scope, not personal growth."
                ),
                "source": "S1",
                "evidence": [
                    {
                        "id": "exp-1-ev-1",
                        "text": (
                            "Membangun dan memelihara layanan API pembayaran dengan Python FastAPI "
                            "yang melayani 500K transaksi bulanan."
                        ),
                        "source": "S1",
                        "confirmed": True,
                    },
                    {
                        "id": "exp-1-ev-2",
                        "text": (
                            "Membantu migrasi database PostgreSQL dan mengoptimalkan indeks query "
                            "laporan settlement."
                        ),
                        "source": "S1",
                        "confirmed": True,
                        "caution": "Supportive role (membantu/assisted), not migration lead.",
                    },
                    {
                        "id": "exp-1-ev-3",
                        "text": (
                            "Menulis 12 suite unit test otomatis menggunakan pytest untuk endpoint "
                            "pembayaran, menurunkan bug rilis sebesar 30%."
                        ),
                        "source": "S1",
                        "confirmed": True,
                    },
                ],
            },
            {
                "id": "exp-2",
                "organization": "Studio Web Fiktif",
                "role": "Software Engineering Intern",
                "period": "Jan 2023 -- Jun 2023",
                "location": "Bandung, Indonesia",
                "caution": "Internship role; do not claim full-time ownership.",
                "source": "S2",
                "evidence": [
                    {
                        "id": "exp-2-ev-1",
                        "text": (
                            "Mengemas layanan internal dengan Docker dan membantu pipeline CI/CD "
                            "menggunakan GitHub Actions."
                        ),
                        "source": "S2",
                        "confirmed": True,
                    }
                ],
            },
        ],
        "leadership": [
            {
                "id": "lead-1",
                "organization": "Python Developer Circle Jakarta (Synthetic)",
                "role": "Event Operations Coordinator",
                "period": "2024 -- Present",
                "caution": "Coordinate meetup logistics; do not claim community founder.",
                "source": "S3",
                "evidence": [
                    {
                        "id": "lead-1-ev-1",
                        "text": (
                            "Coordinated 6 technical workshops for 180+ attendees covering "
                            "API testing and open-source contribution workflows."
                        ),
                        "source": "S3",
                        "confirmed": True,
                    }
                ],
            }
        ],
        "projects": [
            {
                "id": "proj-1",
                "name": "LedgerDiff CLI",
                "period": "2025",
                "project_type": "Python / SQLite / Open Source",
                "status": "prototype",
                "url": "https://github.com/nadia-kusuma-example/ledgerdiff",
                "caution": "Prototype CLI tool; do not claim enterprise production deployment.",
                "source": "S4",
                "evidence": [
                    {
                        "id": "proj-1-ev-1",
                        "text": (
                            "Built a prototype CLI reconciliation tool in Python and SQLite "
                            "validating 10,000 synthetic settlement rows in under 2 seconds."
                        ),
                        "source": "S4",
                        "confirmed": True,
                    }
                ],
            }
        ],
        "skills": {
            "categories": {
                "Languages & Frameworks": ["Python", "FastAPI", "SQL", "TypeScript"],
                "Data & Infrastructure": ["PostgreSQL", "Docker", "GitHub Actions", "SQLite"],
                "Testing & Delivery": ["pytest", "REST API", "Git", "CI/CD"],
            },
            "conditional": ["Redis (caching exposure in staging)", "Grafana (dashboard viewing)"],
        },
        "credentials": [
            {
                "id": "cred-1",
                "name": "PostgreSQL Administration Fundamentals",
                "issuer": "Synthetic Tech Academy",
                "issued": "2024-06",
                "expires": "",
                "source": "S5",
            }
        ],
        "honors": [
            {
                "id": "honor-1",
                "name": "Finalist, National Open Source Tooling Challenge (Synthetic)",
                "year": "2024",
                "caution": "Finalist placement, not first-place winner.",
                "source": "S6",
            }
        ],
        "languages": [
            {"language": "Indonesian", "level": "Native", "source": "S1"},
            {"language": "English", "level": "Professional working proficiency", "source": "S1"},
        ],
        "unknown_biodata": ["salary_expectation", "availability_date", "citizenship_legal_id"],
        "preferences": {
            "conversation_language": "id",
            "cv_language": "en",
            "default_template": "general",
            "pages": 2,
            "paper_size": "letter",
            "excluded": ["Legacy Campus Static Site"],
        },
        "sources": {
            "S1": "Master CV & confirmed career notes (synthetic sample)",
            "S2": "Internship completion record (synthetic sample)",
            "S3": "Community organizer notes (synthetic sample)",
            "S4": "Public repository README (synthetic sample)",
            "S5": "Course completion certificate (synthetic sample)",
            "S6": "Competition announcement (synthetic sample)",
        },
    }


def add_confirmed_evidence(
    profile_path: Path,
    *,
    section: str,
    entry_id: str | None,
    text: str,
    organization: str = "",
    role: str = "",
    period: str = "",
    project_name: str = "",
    project_type: str = "",
    project_status: str = "production",
    caution: str = "",
    source: str = "user_confirmed",
) -> dict[str, Any]:
    """Persist a user-confirmed evidence fact into the local Master Profile Vault."""
    cleaned_text = text.strip()
    if not cleaned_text:
        raise SchemaError("empty_evidence", "Evidence text cannot be empty.")

    raw = load_json_file(profile_path)
    profile = parse_profile(raw)
    existing_ids = set(profile.all_evidence_index().keys())
    today = date.today().isoformat()
    raw["snapshot_date"] = today

    sec = section.strip().lower()
    if sec not in {"experience", "leadership", "projects"}:
        raise SchemaError(
            "invalid_section",
            f"Unsupported section '{section}'. Use experience, leadership, or projects.",
        )

    entries = raw.setdefault(sec, [])
    target_entry: dict[str, Any] | None = None
    if entry_id:
        for item in entries:
            if isinstance(item, dict) and str(item.get("id") or "") == entry_id:
                target_entry = item
                break

    if target_entry is None:
        prefix = {"experience": "exp", "leadership": "lead", "projects": "proj"}[sec]
        new_entry_id = entry_id or f"{prefix}-{len(entries) + 1}"
        if sec == "projects":
            if not project_name.strip():
                raise SchemaError(
                    "missing_project_name",
                    "Creating a new project entry requires 'project_name'.",
                )
            target_entry = {
                "id": new_entry_id,
                "name": project_name.strip(),
                "period": period.strip() or today[:4],
                "project_type": project_type.strip(),
                "status": project_status.strip().lower() or "production",
                "url": "",
                "caution": caution.strip(),
                "source": source,
                "evidence": [],
            }
        else:
            if not organization.strip() or not role.strip():
                raise SchemaError(
                    "missing_entry_metadata",
                    f"Creating a new {sec} entry requires 'organization' and 'role'.",
                )
            target_entry = {
                "id": new_entry_id,
                "organization": organization.strip(),
                "role": role.strip(),
                "period": period.strip() or today[:4],
                "location": "",
                "caution": caution.strip(),
                "source": source,
                "evidence": [],
            }
        entries.append(target_entry)

    ev_list = target_entry.setdefault("evidence", [])
    eid_base = str(target_entry["id"])
    seq = len(ev_list) + 1
    new_ev_id = f"{eid_base}-ev-{seq}"
    while new_ev_id in existing_ids:
        seq += 1
        new_ev_id = f"{eid_base}-ev-{seq}"

    new_fact: dict[str, Any] = {
        "id": new_ev_id,
        "text": cleaned_text,
        "source": source,
        "confirmed": True,
        "version": 1,
    }
    if caution.strip():
        new_fact["caution"] = caution.strip()
    ev_list.append(new_fact)

    # Validate before writing atomically
    parse_profile(raw)
    write_json_atomic(profile_path, raw)
    return {
        "saved": True,
        "profile_path": str(profile_path),
        "section": sec,
        "entry_id": target_entry["id"],
        "evidence_id": new_ev_id,
        "text": cleaned_text,
    }


def sanitize_profile_for_llm(profile: Profile) -> dict[str, Any]:
    """Strip personal contact PII and unconfirmed/excluded items before outbound BYOK calls."""
    excluded_lower = {x.lower() for x in profile.preferences.excluded}

    def _is_excluded(name: str) -> bool:
        low = name.lower()
        return any(ex and ex in low for ex in excluded_lower)

    return {
        "positioning": profile.positioning,
        "preferences": profile.preferences.to_dict(),
        "education": [
            {
                "id": e.id,
                "institution": e.institution,
                "program": e.program,
                "period": e.period,
                "gpa": e.gpa,
                "thesis": e.thesis,
            }
            for e in profile.education
        ],
        "experience": [
            {
                "id": e.id,
                "organization": e.organization,
                "role": e.role,
                "period": e.period,
                "caution": e.caution,
                "evidence": [ev.to_dict() for ev in e.evidence if ev.confirmed],
            }
            for e in profile.experience
            if not _is_excluded(f"{e.organization} {e.role}")
        ],
        "leadership": [
            {
                "id": e.id,
                "organization": e.organization,
                "role": e.role,
                "period": e.period,
                "caution": e.caution,
                "evidence": [ev.to_dict() for ev in e.evidence if ev.confirmed],
            }
            for e in profile.leadership
            if not _is_excluded(f"{e.organization} {e.role}")
        ],
        "projects": [
            {
                "id": p.id,
                "name": p.name,
                "period": p.period,
                "project_type": p.project_type,
                "status": p.status,
                "caution": p.caution,
                "evidence": [ev.to_dict() for ev in p.evidence if ev.confirmed],
            }
            for p in profile.projects
            if not _is_excluded(p.name)
        ],
        "skills": profile.skills.to_dict(),
        "honors": [h.to_dict() for h in profile.honors],
        "credentials": [c.to_dict() for c in profile.credentials],
        "languages": [lang.to_dict() for lang in profile.languages],
        "excluded_pii_fields": ["full_name", "email", "phone", "location", "linkedin", "github"],
    }
