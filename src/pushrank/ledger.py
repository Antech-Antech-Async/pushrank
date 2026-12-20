"""Immutable local Application Ledger (~/.pushrank/applications/ledger.json) for interview traceability.

Records every audited CV build (spec SHA-256, template, exact evidence_ids claimed, artifact paths,
and QA summary) so candidates and AI agents can retrieve the exact resume submitted to any company
weeks later during interview preparation.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pushrank.schema import ResumeSpec, write_json_atomic


def resolve_ledger_path(explicit_path: str | Path | None = None) -> Path:
    if explicit_path:
        return Path(explicit_path).expanduser()
    env_path = os.environ.get("PUSHRANK_LEDGER", "").strip()
    if env_path:
        return Path(env_path).expanduser()
    return Path.home() / ".pushrank" / "applications" / "ledger.json"


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", (text or "").strip().lower()).strip("_")
    return cleaned[:48] or "application"


def compute_spec_sha256(spec: ResumeSpec) -> str:
    canonical = json.dumps(spec.to_dict(), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def collect_claimed_evidence_ids(spec: ResumeSpec) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for block in (*spec.experience, *spec.leadership, *spec.projects):
        for bullet in block.bullets:
            for eid in bullet.evidence_ids:
                if eid not in seen:
                    seen.add(eid)
                    ordered.append(eid)
    return ordered


def load_ledger(path: str | Path | None = None) -> list[dict[str, Any]]:
    target = resolve_ledger_path(path)
    if not target.is_file():
        return []
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return []
    if isinstance(raw, dict) and isinstance(raw.get("applications"), list):
        return [dict(item) for item in raw["applications"] if isinstance(item, dict)]
    return []


def record_application(
    spec: ResumeSpec,
    *,
    tex_path: str | None,
    pdf_path: str | None,
    audit_report_path: str | None,
    spec_snapshot_path: str | None,
    audit_summary: dict[str, Any],
    qa_summary: dict[str, Any],
    ledger_path: str | Path | None = None,
) -> dict[str, Any]:
    """Append an audited CV build record to the local Application Ledger atomically."""
    target = resolve_ledger_path(ledger_path)
    entries = load_ledger(target)

    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    spec_hash = compute_spec_sha256(spec)
    slug = _slugify(f"{spec.target_company}_{spec.target_role}")
    app_id = f"{slug}_{spec_hash[:8]}"

    layout_qa = qa_summary.get("layout_qa") if isinstance(qa_summary, dict) else {}
    record: dict[str, Any] = {
        "application_id": app_id,
        "timestamp_utc": now_utc,
        "target_company": spec.target_company or "",
        "target_role": spec.target_role,
        "template": spec.template,
        "paper_size": spec.paper_size,
        "spec_sha256": spec_hash,
        "evidence_ids_used": collect_claimed_evidence_ids(spec),
        "entry_ids_used": {
            "experience": [b.entry_id for b in spec.experience],
            "leadership": [b.entry_id for b in spec.leadership],
            "projects": [b.entry_id for b in spec.projects],
            "education": list(spec.education_ids),
        },
        "artifacts": {
            "tex_path": tex_path,
            "pdf_path": pdf_path,
            "audit_report_path": audit_report_path,
            "spec_snapshot_path": spec_snapshot_path,
        },
        "audit": {
            "passed": bool(audit_summary.get("passed", False)),
            "error_count": int(audit_summary.get("error_count", 0)),
            "warning_count": int(audit_summary.get("warning_count", 0)),
        },
        "qa": {
            "pdf_compiled": bool(qa_summary.get("pdf_compiled", False)) if isinstance(qa_summary, dict) else False,
            "page_count": qa_summary.get("page_count") if isinstance(qa_summary, dict) else None,
            "ats_text_ok": qa_summary.get("ats_text_ok") if isinstance(qa_summary, dict) else None,
            "proportional": layout_qa.get("proportional") if isinstance(layout_qa, dict) else None,
        },
    }

    entries.append(record)
    write_json_atomic(
        target,
        {
            "ledger_version": "1.0",
            "updated_utc": now_utc,
            "applications": entries,
        },
    )
    return record


def query_applications(
    *,
    company: str = "",
    role: str = "",
    limit: int = 20,
    ledger_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Query past tailored CV snapshots newest-first for interview prep and audit review."""
    entries = load_ledger(ledger_path)
    comp_q = (company or "").strip().lower()
    role_q = (role or "").strip().lower()
    filtered = [
        item
        for item in reversed(entries)
        if (not comp_q or comp_q in str(item.get("target_company", "")).lower())
        and (not role_q or role_q in str(item.get("target_role", "")).lower())
    ]
    return filtered[: max(1, int(limit))]
