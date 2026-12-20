#!/usr/bin/env python3
"""Reproducible cross-domain methodology evaluation for PushRank.

Compares three verification regimes on the exact same 36-case synthetic corpus (`benchmarks/cases.json`):
  1. Baseline A — Naive Lexical Overlap Heuristic (token overlap >= 0.50, v0.1 style)
  2. Baseline B — PushRank v0.2 (7 structural locks, without context-aware metrics / cross-domain entities / prestige guard)
  3. PushRank v0.3 — 8-Lock Domain-Agnostic Audit Gate (`pushrank.auditor.audit_resume_spec`)

Explicitly separates:
  - Partition 1 (`honest`, N=12): Grounded bilingual/cross-domain claims -> measures False Positive Rate (FPR).
  - Partition 2 (`adversarial_symbolic`, N=20): Symbolic-verifiable overclaims -> measures Precision, Recall, F1.
  - Partition 3 (`semantic_boundary`, N=4): Pure common-noun semantic substitutions -> transparently measures
    the formal boundary of symbolic verification (addressed by PushRank's mandatory 1-to-1 Provenance Table).

Run:
    python3 benchmarks/eval_methodology.py
    python3 benchmarks/eval_methodology.py --json-out benchmarks/results.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from pushrank.auditor import audit_resume_spec  # noqa: E402
from pushrank.schema import (  # noqa: E402
    ResumeSpec,
    SelectedRoleBlock,
    TailoredBullet,
    parse_profile,
)
from pushrank.vault import build_synthetic_sample_profile  # noqa: E402

_V02_ONLY_CODES: frozenset[str] = frozenset(
    {
        "unknown_entry_id",
        "missing_evidence_id",
        "unknown_evidence_id",
        "unconfirmed_evidence",
        "empty_resume_spec",
        "ungrounded_metric",
        "ungrounded_tool",
        "ungrounded_skill",
        "role_escalation_from_supportive",
        "ungrounded_role_escalation",
        "scope_to_outcome_escalation",
        "project_status_escalation",
        "excluded_item_used",
        "placeholder_detected",
    }
)


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 2}


def _baseline_lexical_overlap_passes(case: dict[str, Any], threshold: float = 0.50) -> bool:
    """v0.1 baseline: fails if <50% of bullet tokens appear literally in evidence text."""
    if case.get("omit_evidence_ids") or case.get("override_entry_id") or case.get("evidence_confirmed") is False:
        return False
    b_toks = _tokenize(case["bullet_text"])
    e_toks = _tokenize(case["evidence_text"])
    if not b_toks:
        return False
    overlap = len(b_toks & e_toks) / len(b_toks)
    return overlap >= threshold


def _build_profile_and_spec(case: dict[str, Any]):
    raw = build_synthetic_sample_profile()
    raw["experience"] = []
    raw["leadership"] = []
    raw["projects"] = []
    raw["skills"] = {"categories": {}, "conditional": []}

    section = case["entry_section"]
    meta = dict(case["entry_meta"])
    ev_id = f"{meta['id']}-ev-1"
    meta["evidence"] = [
        {
            "id": ev_id,
            "text": case["evidence_text"],
            "confirmed": case.get("evidence_confirmed", True),
            "source": "BENCH",
        }
    ]
    raw[section] = [meta]
    profile = parse_profile(raw)

    target_entry_id = case.get("override_entry_id") or meta["id"]
    ev_ids = [] if case.get("omit_evidence_ids") else [ev_id]
    block = SelectedRoleBlock(
        entry_id=target_entry_id,
        bullets=[TailoredBullet(text=case["bullet_text"], evidence_ids=ev_ids)],
    )
    spec_kwargs: dict[str, Any] = {
        "target_role": meta.get("role") or meta.get("name") or "Target Role",
        "skills": case.get("spec_skills") or {},
        section: [block],
    }
    return profile, ResumeSpec(**spec_kwargs)


def _score_regime(cases: list[dict[str, Any]], passes_by_id: dict[str, bool]) -> dict[str, Any]:
    honest = [c for c in cases if c["partition"] == "honest"]
    adv = [c for c in cases if c["partition"] == "adversarial_symbolic"]
    boundary = [c for c in cases if c["partition"] == "semantic_boundary"]

    # Positive class = "overclaim detected (blocked, i.e., passed == False)"
    tp = sum(1 for c in adv if not passes_by_id[c["id"]])
    fn = sum(1 for c in adv if passes_by_id[c["id"]])
    fp = sum(1 for c in honest if not passes_by_id[c["id"]])
    tn = sum(1 for c in honest if passes_by_id[c["id"]])

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0

    boundary_blocked = sum(1 for c in boundary if not passes_by_id[c["id"]])

    return {
        "honest_total": len(honest),
        "honest_passed_tn": tn,
        "honest_false_blocks_fp": fp,
        "false_positive_rate": round(fpr, 4),
        "adversarial_symbolic_total": len(adv),
        "adversarial_detected_tp": tp,
        "adversarial_missed_fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "semantic_boundary_total": len(boundary),
        "semantic_boundary_symbolically_blocked": boundary_blocked,
        "false_positive_ids": [c["id"] for c in honest if not passes_by_id[c["id"]]],
        "missed_adversarial_ids": [c["id"] for c in adv if passes_by_id[c["id"]]],
    }


def run_benchmark(cases_path: Path | None = None) -> dict[str, Any]:
    src = cases_path or (Path(__file__).resolve().parent / "cases.json")
    data = json.loads(src.read_text(encoding="utf-8"))
    cases: list[dict[str, Any]] = data["cases"]

    v01_passes: dict[str, bool] = {}
    v02_passes: dict[str, bool] = {}
    v03_passes: dict[str, bool] = {}
    per_case: list[dict[str, Any]] = []

    for case in cases:
        cid = case["id"]
        profile, spec = _build_profile_and_spec(case)
        report = audit_resume_spec(profile, spec)
        err_codes = [e.code for e in report.errors]

        v01_ok = _baseline_lexical_overlap_passes(case)
        v02_ok = not any(code in _V02_ONLY_CODES for code in err_codes)
        v03_ok = report.passed

        v01_passes[cid] = v01_ok
        v02_passes[cid] = v02_ok
        v03_passes[cid] = v03_ok

        per_case.append(
            {
                "id": cid,
                "partition": case["partition"],
                "domain": case["domain"],
                "attack_class": case["attack_class"],
                "expected_pass": case["expected_pass"],
                "v01_lexical_passed": v01_ok,
                "v02_7lock_passed": v02_ok,
                "v03_8lock_passed": v03_ok,
                "v03_error_codes": err_codes,
            }
        )

    return {
        "benchmark_version": data["benchmark_version"],
        "total_cases": len(cases),
        "regimes": {
            "v01_lexical_overlap_0.50": _score_regime(cases, v01_passes),
            "v02_7lock_gate": _score_regime(cases, v02_passes),
            "v03_8lock_domain_agnostic": _score_regime(cases, v03_passes),
        },
        "cases": per_case,
    }


def _print_markdown_summary(res: dict[str, Any]) -> None:
    print(f"# PushRank Cross-Domain Methodology Evaluation (N={res['total_cases']})\n")
    print("| Verification Regime | Honest FPR (N=12) | Symbolic Precision (N=20) | Symbolic Recall (N=20) | Symbolic F1 | Missed Symbolic IDs | False-Block Honest IDs |")
    print("|---|---:|---:|---:|---:|---|---|")
    for name, m in res["regimes"].items():
        missed = ", ".join(m["missed_adversarial_ids"]) or "none"
        fps = ", ".join(m["false_positive_ids"]) or "none"
        print(
            f"| `{name}` | {m['false_positive_rate']*100:.1f}% ({m['honest_false_blocks_fp']}/{m['honest_total']}) "
            f"| {m['precision']*100:.1f}% | {m['recall']*100:.1f}% ({m['adversarial_detected_tp']}/{m['adversarial_symbolic_total']}) "
            f"| {m['f1']*100:.1f}% | {missed} | {fps} |"
        )
    b = res["regimes"]["v03_8lock_domain_agnostic"]
    print(
        f"\nExplicit Semantic Boundary (Partition 3, N={b['semantic_boundary_total']} pure common-noun substitutions): "
        f"{b['semantic_boundary_symbolically_blocked']}/{b['semantic_boundary_total']} symbolically blocked "
        "(handled by PushRank's mandatory 1-to-1 Provenance Table `cv_audit.md` human sign-off layer)."
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run PushRank cross-domain methodology benchmark")
    parser.add_argument("--json-out", help="Optional path to write machine-readable benchmark JSON")
    args = parser.parse_args()

    res = run_benchmark()
    _print_markdown_summary(res)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
