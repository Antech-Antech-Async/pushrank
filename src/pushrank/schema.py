"""Canonical schema for PushRank Master Profile Vault (v2) and Tailored Resume Spec."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "2.0"
VALID_PROJECT_STATUSES = frozenset({"concept", "prototype", "production"})
VALID_TEMPLATES = frozenset({"harvard", "mit", "general"})
VALID_PAPER_SIZES = frozenset({"letter", "a4"})


class SchemaError(ValueError):
    """Structured validation error with machine-readable code."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "details": self.details}


def _clean_str(val: Any, default: str = "") -> str:
    return str(val).strip() if val is not None else default


def _clean_str_list(val: Any) -> list[str]:
    if not isinstance(val, list):
        return []
    return [str(v).strip() for v in val if str(v).strip()]


def content_hash(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class Identity:
    full_name: str
    preferred_name: str = ""
    location: str = ""
    email: str = ""
    phone: str = ""
    linkedin: str = ""
    portfolio: str = ""
    github: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "full_name": self.full_name,
            "preferred_name": self.preferred_name,
            "location": self.location,
            "email": self.email,
            "phone": self.phone,
            "linkedin": self.linkedin,
            "portfolio": self.portfolio,
            "github": self.github,
        }


@dataclass(frozen=True)
class EvidenceFact:
    id: str
    text: str
    source: str = "user_confirmed"
    confirmed: bool = True
    caution: str = ""
    version: int = 1

    @property
    def digest(self) -> str:
        return content_hash(self.text)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "text": self.text,
            "source": self.source,
            "confirmed": self.confirmed,
            "version": self.version,
        }
        if self.caution:
            data["caution"] = self.caution
        return data


@dataclass(frozen=True)
class EducationEntry:
    id: str
    institution: str
    program: str
    period: str
    gpa: str = ""
    thesis: str = ""
    degree_conferral: str = ""
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "institution": self.institution,
            "program": self.program,
            "period": self.period,
            "gpa": self.gpa,
            "thesis": self.thesis,
            "degree_conferral": self.degree_conferral,
            "source": self.source,
        }


@dataclass(frozen=True)
class RoleEntry:
    """Work experience or leadership entry with locked identity and evidence facts."""

    id: str
    organization: str
    role: str
    period: str
    location: str = ""
    caution: str = ""
    source: str = ""
    evidence: list[EvidenceFact] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "organization": self.organization,
            "role": self.role,
            "period": self.period,
            "location": self.location,
            "caution": self.caution,
            "source": self.source,
            "evidence": [e.to_dict() for e in self.evidence],
        }


@dataclass(frozen=True)
class ProjectEntry:
    id: str
    name: str
    period: str
    project_type: str = ""  # e.g., "Python / FastAPI" or "Product Case Study"
    status: str = "production"  # concept | prototype | production
    url: str = ""
    caution: str = ""
    source: str = ""
    evidence: list[EvidenceFact] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "period": self.period,
            "project_type": self.project_type,
            "status": self.status,
            "url": self.url,
            "caution": self.caution,
            "source": self.source,
            "evidence": [e.to_dict() for e in self.evidence],
        }


@dataclass(frozen=True)
class CredentialEntry:
    id: str
    name: str
    issuer: str = ""
    issued: str = ""
    expires: str = ""
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "issuer": self.issuer,
            "issued": self.issued,
            "expires": self.expires,
            "source": self.source,
        }


@dataclass(frozen=True)
class HonorEntry:
    id: str
    name: str
    year: str = ""
    caution: str = ""
    source: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "year": self.year,
            "caution": self.caution,
            "source": self.source,
        }


@dataclass(frozen=True)
class LanguageEntry:
    language: str
    level: str
    source: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"language": self.language, "level": self.level, "source": self.source}


@dataclass(frozen=True)
class SkillsBank:
    categories: dict[str, list[str]] = field(default_factory=dict)
    conditional: list[str] = field(default_factory=list)

    def all_confirmed_skills(self) -> list[str]:
        items: list[str] = []
        for vals in self.categories.values():
            items.extend(vals)
        items.extend(self.conditional)
        return items

    def to_dict(self) -> dict[str, Any]:
        return {
            "categories": {k: list(v) for k, v in self.categories.items()},
            "conditional": list(self.conditional),
        }


@dataclass(frozen=True)
class Preferences:
    conversation_language: str = "id"
    cv_language: str = "en"
    default_template: str = "general"
    pages: int = 2
    paper_size: str = "letter"
    excluded: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "conversation_language": self.conversation_language,
            "cv_language": self.cv_language,
            "default_template": self.default_template,
            "pages": self.pages,
            "paper_size": self.paper_size,
            "excluded": list(self.excluded),
        }


@dataclass(frozen=True)
class Profile:
    """Canonical local Master Profile Vault modeled on career-kit best practices."""

    schema_version: str
    snapshot_date: str
    identity: Identity
    positioning: str = ""
    education: list[EducationEntry] = field(default_factory=list)
    experience: list[RoleEntry] = field(default_factory=list)
    leadership: list[RoleEntry] = field(default_factory=list)
    projects: list[ProjectEntry] = field(default_factory=list)
    skills: SkillsBank = field(default_factory=SkillsBank)
    credentials: list[CredentialEntry] = field(default_factory=list)
    honors: list[HonorEntry] = field(default_factory=list)
    languages: list[LanguageEntry] = field(default_factory=list)
    unknown_biodata: list[str] = field(default_factory=list)
    preferences: Preferences = field(default_factory=Preferences)
    sources: dict[str, str] = field(default_factory=dict)

    def all_evidence_index(self) -> dict[str, tuple[str, Any, EvidenceFact]]:
        """Return map of evidence_id -> (kind, parent_entry, EvidenceFact)."""
        idx: dict[str, tuple[str, Any, EvidenceFact]] = {}
        for exp in self.experience:
            for ev in exp.evidence:
                idx[ev.id] = ("experience", exp, ev)
        for lead in self.leadership:
            for ev in lead.evidence:
                idx[ev.id] = ("leadership", lead, ev)
        for proj in self.projects:
            for ev in proj.evidence:
                idx[ev.id] = ("project", proj, ev)
        return idx

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "snapshot_date": self.snapshot_date,
            "identity": self.identity.to_dict(),
            "positioning": self.positioning,
            "education": [e.to_dict() for e in self.education],
            "experience": [e.to_dict() for e in self.experience],
            "leadership": [e.to_dict() for e in self.leadership],
            "projects": [p.to_dict() for p in self.projects],
            "skills": self.skills.to_dict(),
            "credentials": [c.to_dict() for c in self.credentials],
            "honors": [h.to_dict() for h in self.honors],
            "languages": [lang.to_dict() for lang in self.languages],
            "unknown_biodata": list(self.unknown_biodata),
            "preferences": self.preferences.to_dict(),
            "sources": dict(self.sources),
        }


# --- Tailored Resume Spec (Contract between AI Agent/BYOK and Audit Gate + LaTeX Renderer) ---


@dataclass(frozen=True)
class TailoredBullet:
    text: str
    evidence_ids: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {"text": self.text, "evidence_ids": list(self.evidence_ids)}


@dataclass(frozen=True)
class SelectedRoleBlock:
    entry_id: str
    bullets: list[TailoredBullet]

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "bullets": [b.to_dict() for b in self.bullets],
        }


@dataclass(frozen=True)
class ResumeSpec:
    """Structured tailored CV spec — Agent chooses IDs & writes bullets; Identity comes from Vault."""

    target_role: str
    target_company: str = ""
    template: str = "general"
    paper_size: str = "letter"
    target_pages: int = 2
    summary: str = ""
    skills: dict[str, list[str]] = field(default_factory=dict)
    experience: list[SelectedRoleBlock] = field(default_factory=list)
    leadership: list[SelectedRoleBlock] = field(default_factory=list)
    projects: list[SelectedRoleBlock] = field(default_factory=list)
    education_ids: list[str] = field(default_factory=list)
    honor_ids: list[str] = field(default_factory=list)
    credential_ids: list[str] = field(default_factory=list)
    include_languages: bool = True
    override_excluded: list[str] = field(default_factory=list)
    human_approved: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_role": self.target_role,
            "target_company": self.target_company,
            "template": self.template,
            "paper_size": self.paper_size,
            "target_pages": self.target_pages,
            "summary": self.summary,
            "skills": {k: list(v) for k, v in self.skills.items()},
            "experience": [e.to_dict() for e in self.experience],
            "leadership": [lead.to_dict() for lead in self.leadership],
            "projects": [p.to_dict() for p in self.projects],
            "education_ids": list(self.education_ids),
            "honor_ids": list(self.honor_ids),
            "credential_ids": list(self.credential_ids),
            "include_languages": self.include_languages,
            "override_excluded": list(self.override_excluded),
            "human_approved": self.human_approved,
        }


def _parse_evidence_list(raw_list: Any, prefix: str) -> list[EvidenceFact]:
    if not isinstance(raw_list, list):
        return []
    facts: list[EvidenceFact] = []
    for i, item in enumerate(raw_list, start=1):
        if isinstance(item, str):
            text = item.strip()
            if text:
                facts.append(EvidenceFact(id=f"{prefix}-ev-{i}", text=text))
        elif isinstance(item, dict):
            text = _clean_str(item.get("text"))
            if not text:
                continue
            facts.append(
                EvidenceFact(
                    id=_clean_str(item.get("id")) or f"{prefix}-ev-{i}",
                    text=text,
                    source=_clean_str(item.get("source"), "user_confirmed"),
                    confirmed=bool(item.get("confirmed", True)),
                    caution=_clean_str(item.get("caution")),
                    version=int(item.get("version") or 1),
                )
            )
    return facts


def parse_profile(raw: Any) -> Profile:
    """Validate and parse a Master Profile JSON dict into a typed Profile."""
    if not isinstance(raw, dict):
        raise SchemaError("invalid_profile", "Profile must be a JSON object.")

    raw_id = raw.get("identity")
    if not isinstance(raw_id, dict) or not _clean_str(raw_id.get("full_name")):
        raise SchemaError("missing_identity", "Profile requires 'identity.full_name'.")

    identity = Identity(
        full_name=_clean_str(raw_id.get("full_name")),
        preferred_name=_clean_str(raw_id.get("preferred_name")),
        location=_clean_str(raw_id.get("location")),
        email=_clean_str(raw_id.get("email")),
        phone=_clean_str(raw_id.get("phone")),
        linkedin=_clean_str(raw_id.get("linkedin")),
        portfolio=_clean_str(raw_id.get("portfolio")),
        github=_clean_str(raw_id.get("github")),
    )

    seen_ev_ids: set[str] = set()

    def _register_ev(facts: list[EvidenceFact]) -> list[EvidenceFact]:
        for f in facts:
            if f.id in seen_ev_ids:
                raise SchemaError(
                    "duplicate_evidence_id",
                    f"Duplicate evidence id '{f.id}' in profile.",
                    {"evidence_id": f.id},
                )
            seen_ev_ids.add(f.id)
        return facts

    education: list[EducationEntry] = []
    raw_edu = raw.get("education") or []
    if isinstance(raw_edu, dict):
        raw_edu = [raw_edu]
    for i, item in enumerate(raw_edu, start=1):
        if not isinstance(item, dict):
            continue
        education.append(
            EducationEntry(
                id=_clean_str(item.get("id")) or f"edu-{i}",
                institution=_clean_str(item.get("institution")),
                program=_clean_str(item.get("program")),
                period=_clean_str(item.get("period")),
                gpa=_clean_str(item.get("gpa")),
                thesis=_clean_str(item.get("thesis")),
                degree_conferral=_clean_str(item.get("degree_conferral")),
                source=_clean_str(item.get("source")),
            )
        )

    experience: list[RoleEntry] = []
    for i, item in enumerate(raw.get("experience") or [], start=1):
        if not isinstance(item, dict):
            continue
        eid = _clean_str(item.get("id")) or f"exp-{i}"
        raw_ev = item.get("evidence") if "evidence" in item else item.get("scope", [])
        experience.append(
            RoleEntry(
                id=eid,
                organization=_clean_str(item.get("organization") or item.get("company")),
                role=_clean_str(item.get("role")),
                period=_clean_str(item.get("period")),
                location=_clean_str(item.get("location")),
                caution=_clean_str(item.get("caution")),
                source=_clean_str(item.get("source")),
                evidence=_register_ev(_parse_evidence_list(raw_ev, eid)),
            )
        )

    leadership: list[RoleEntry] = []
    for i, item in enumerate(raw.get("leadership") or [], start=1):
        if not isinstance(item, dict):
            continue
        lid = _clean_str(item.get("id")) or f"lead-{i}"
        raw_ev = item.get("evidence") if "evidence" in item else item.get("metrics", [])
        leadership.append(
            RoleEntry(
                id=lid,
                organization=_clean_str(item.get("organization")),
                role=_clean_str(item.get("role")),
                period=_clean_str(item.get("period")),
                location=_clean_str(item.get("location")),
                caution=_clean_str(item.get("caution")),
                source=_clean_str(item.get("source")),
                evidence=_register_ev(_parse_evidence_list(raw_ev, lid)),
            )
        )

    projects: list[ProjectEntry] = []
    for i, item in enumerate(raw.get("projects") or [], start=1):
        if not isinstance(item, dict):
            continue
        pid = _clean_str(item.get("id")) or f"proj-{i}"
        raw_ev = item.get("evidence")
        if raw_ev is None:
            raw_ev = list(item.get("scope") or []) + list(item.get("metrics") or [])
        status = _clean_str(item.get("status"), "production").lower()
        if status not in VALID_PROJECT_STATUSES:
            status = "production"
        projects.append(
            ProjectEntry(
                id=pid,
                name=_clean_str(item.get("name")),
                period=_clean_str(item.get("period")),
                project_type=_clean_str(item.get("project_type") or item.get("type")),
                status=status,
                url=_clean_str(item.get("url")),
                caution=_clean_str(item.get("caution")),
                source=_clean_str(item.get("source")),
                evidence=_register_ev(_parse_evidence_list(raw_ev, pid)),
            )
        )

    raw_skills = raw.get("skills") or {}
    categories: dict[str, list[str]] = {}
    conditional: list[str] = []
    if isinstance(raw_skills, dict):
        if "categories" in raw_skills and isinstance(raw_skills["categories"], dict):
            for k, v in raw_skills["categories"].items():
                cleaned = _clean_str_list(v)
                if cleaned:
                    categories[str(k)] = cleaned
            conditional = _clean_str_list(raw_skills.get("conditional"))
        else:
            for k, v in raw_skills.items():
                if k == "conditional":
                    conditional = _clean_str_list(v)
                elif k == "source":
                    continue
                elif isinstance(v, list):
                    cleaned = _clean_str_list(v)
                    if cleaned:
                        categories[str(k)] = cleaned

    credentials: list[CredentialEntry] = []
    for i, item in enumerate(raw.get("credentials") or [], start=1):
        if not isinstance(item, dict):
            continue
        credentials.append(
            CredentialEntry(
                id=_clean_str(item.get("id")) or f"cred-{i}",
                name=_clean_str(item.get("name")),
                issuer=_clean_str(item.get("issuer")),
                issued=_clean_str(item.get("issued")),
                expires=_clean_str(item.get("expires")),
                source=_clean_str(item.get("source")),
            )
        )

    honors: list[HonorEntry] = []
    for i, item in enumerate(raw.get("honors") or [], start=1):
        if not isinstance(item, dict):
            continue
        honors.append(
            HonorEntry(
                id=_clean_str(item.get("id")) or f"honor-{i}",
                name=_clean_str(item.get("name")),
                year=_clean_str(item.get("year")),
                caution=_clean_str(item.get("caution")),
                source=_clean_str(item.get("source")),
            )
        )

    languages: list[LanguageEntry] = []
    for item in raw.get("languages") or []:
        if isinstance(item, dict) and _clean_str(item.get("language")):
            languages.append(
                LanguageEntry(
                    language=_clean_str(item.get("language")),
                    level=_clean_str(item.get("level")),
                    source=_clean_str(item.get("source")),
                )
            )

    raw_prefs = raw.get("preferences") if isinstance(raw.get("preferences"), dict) else {}
    prefs = Preferences(
        conversation_language=_clean_str(raw_prefs.get("conversation_language"), "id"),
        cv_language=_clean_str(raw_prefs.get("cv_language"), "en"),
        default_template=_clean_str(raw_prefs.get("default_template"), "general").lower(),
        pages=int(raw_prefs.get("pages") or raw_prefs.get("general_pages") or 2),
        paper_size=_clean_str(raw_prefs.get("paper_size"), "letter").lower(),
        excluded=_clean_str_list(raw_prefs.get("excluded")),
    )

    raw_sources = raw.get("sources") if isinstance(raw.get("sources"), dict) else {}
    sources = {str(k): _clean_str(v) for k, v in raw_sources.items()}

    return Profile(
        schema_version=_clean_str(raw.get("schema_version"), SCHEMA_VERSION),
        snapshot_date=_clean_str(raw.get("snapshot_date")),
        identity=identity,
        positioning=_clean_str(raw.get("positioning")),
        education=education,
        experience=experience,
        leadership=leadership,
        projects=projects,
        skills=SkillsBank(categories=categories, conditional=conditional),
        credentials=credentials,
        honors=honors,
        languages=languages,
        unknown_biodata=_clean_str_list(raw.get("unknown_biodata")),
        preferences=prefs,
        sources=sources,
    )


def _parse_role_blocks(raw_list: Any) -> list[SelectedRoleBlock]:
    if not isinstance(raw_list, list):
        return []
    blocks: list[SelectedRoleBlock] = []
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        entry_id = _clean_str(
            item.get("entry_id")
            or item.get("experience_id")
            or item.get("leadership_id")
            or item.get("project_id")
        )
        bullets: list[TailoredBullet] = []
        for b in item.get("bullets") or []:
            if isinstance(b, dict) and _clean_str(b.get("text")):
                bullets.append(
                    TailoredBullet(
                        text=_clean_str(b.get("text")),
                        evidence_ids=_clean_str_list(b.get("evidence_ids")),
                    )
                )
        if entry_id:
            blocks.append(SelectedRoleBlock(entry_id=entry_id, bullets=bullets))
    return blocks


def parse_resume_spec(raw: Any) -> ResumeSpec:
    """Validate and parse a Tailored Resume Spec JSON dict."""
    if not isinstance(raw, dict):
        raise SchemaError("invalid_spec", "Resume spec must be a JSON object.")

    target_role = _clean_str(raw.get("target_role"))
    if not target_role:
        raise SchemaError("missing_target_role", "Resume spec requires 'target_role'.")

    raw_tpl = _clean_str(raw.get("template"), "general")
    template = raw_tpl if (raw_tpl.endswith(".tex") or "/" in raw_tpl or "\\" in raw_tpl) else raw_tpl.lower()
    paper_size = _clean_str(raw.get("paper_size"), "letter").lower()
    if paper_size not in VALID_PAPER_SIZES:
        raise SchemaError(
            "invalid_paper_size",
            f"Unsupported paper_size '{paper_size}'. Use 'letter' or 'a4'.",
        )

    raw_skills = raw.get("skills") or {}
    skills: dict[str, list[str]] = {}
    if isinstance(raw_skills, dict):
        for k, v in raw_skills.items():
            cleaned = _clean_str_list(v)
            if cleaned:
                skills[str(k)] = cleaned

    return ResumeSpec(
        target_role=target_role,
        target_company=_clean_str(raw.get("target_company")),
        template=template,
        paper_size=paper_size,
        target_pages=int(raw.get("target_pages") or 2),
        summary=_clean_str(raw.get("summary")),
        skills=skills,
        experience=_parse_role_blocks(raw.get("experience")),
        leadership=_parse_role_blocks(raw.get("leadership")),
        projects=_parse_role_blocks(raw.get("projects")),
        education_ids=_clean_str_list(raw.get("education_ids")),
        honor_ids=_clean_str_list(raw.get("honor_ids")),
        credential_ids=_clean_str_list(raw.get("credential_ids")),
        include_languages=bool(raw.get("include_languages", True)),
        override_excluded=_clean_str_list(raw.get("override_excluded")),
        human_approved=bool(raw.get("human_approved", False)),
    )


def load_json_file(path: Path) -> Any:
    if not path.is_file():
        raise SchemaError("file_not_found", f"File not found: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SchemaError("invalid_json", f"Invalid JSON in {path}: {exc}") from exc


def write_json_atomic(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)
    return path
