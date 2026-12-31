"""Fail-closed dataset loader, hash verifier, license gate, and leakage detector."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from jvh.evaluation.schema import EvalCase

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_EVAL_DIR = ROOT / "datasets" / "eval"
DEFAULT_MANIFEST = DEFAULT_EVAL_DIR / "manifest_v1.json"

COMMERCIAL_ALLOWED_LICENSES = frozenset(
    {
        "original_synthetic_jvh",
        "mit",
        "apache-2.0",
        "bsd-2-clause",
        "bsd-3-clause",
        "cc-by-4.0",
        "cc0-1.0",
        "public_domain",
    }
)
FORBIDDEN_LICENSE_TOKENS = ("nc", "non-commercial", "noncommercial", "research_only", "restricted", "unknown")
ALLOWED_CONSENT_STATUSES = frozenset({"synthetic_original", "explicit_opt_in", "public_domain"})


class DatasetIntegrityError(RuntimeError):
    """Raised when required evaluation artifacts are missing, corrupted, or leaked."""


@dataclass
class LeakageReport:
    exact_input_overlaps: list[tuple[str, str, str, str]] = field(default_factory=list)
    paraphrase_group_overlaps: list[tuple[str, str, str]] = field(default_factory=list)
    source_group_overlaps: list[tuple[str, str, str]] = field(default_factory=list)
    near_duplicate_overlaps: list[tuple[str, str, float]] = field(default_factory=list)

    @property
    def has_leakage(self) -> bool:
        return bool(
            self.exact_input_overlaps
            or self.paraphrase_group_overlaps
            or self.source_group_overlaps
            or self.near_duplicate_overlaps
        )

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "has_leakage": self.has_leakage}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s\u0900-\u097f]", " ", (text or "").lower())).strip()


def _tokens(text: str) -> set[str]:
    return set(_norm(text).split())


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_license_and_consent(license_value: str, consent_status: str) -> tuple[bool, list[str]]:
    """Fail-closed check for actual commercial-use permission and explicit consent."""
    reasons: list[str] = []
    lic = (license_value or "").strip().lower()
    consent = (consent_status or "").strip().lower()

    if not lic:
        reasons.append("missing_license")
    elif any(tok in lic for tok in FORBIDDEN_LICENSE_TOKENS) and lic not in COMMERCIAL_ALLOWED_LICENSES:
        reasons.append(f"non_commercial_or_restricted_license:{lic}")
    elif lic not in COMMERCIAL_ALLOWED_LICENSES:
        reasons.append(f"unverified_license:{lic}")

    if not consent:
        reasons.append("missing_consent_status")
    elif consent not in ALLOWED_CONSENT_STATUSES:
        reasons.append(f"invalid_consent_status:{consent}")

    return (len(reasons) == 0), reasons


def _load_jsonl_strict(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise DatasetIntegrityError(f"BLOCKED: Required dataset file is missing: {path}")
    rows: list[dict[str, Any]] = []
    for idx, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise DatasetIntegrityError(f"BLOCKED: Corrupt JSONL at {path}:{idx}: {exc}") from exc
        if not isinstance(obj, dict):
            raise DatasetIntegrityError(f"BLOCKED: Non-object JSONL row at {path}:{idx}")
        rows.append(obj)
    if not rows:
        raise DatasetIntegrityError(f"BLOCKED: Dataset file is empty: {path}")
    return rows


def validate_manifest(manifest_path: Path = DEFAULT_MANIFEST) -> dict[str, Any]:
    """Validate manifest hashes, row counts, required IDs, and license/consent."""
    if not manifest_path.exists():
        raise DatasetIntegrityError(f"BLOCKED: Evaluation manifest missing: {manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DatasetIntegrityError(f"BLOCKED: Corrupt manifest JSON at {manifest_path}: {exc}") from exc

    splits = manifest.get("splits")
    if not isinstance(splits, dict) or not splits:
        raise DatasetIntegrityError(f"BLOCKED: Manifest defines no splits: {manifest_path}")

    base_dir = manifest_path.parent
    seen_ids: set[str] = set()
    split_cases: dict[str, list[EvalCase]] = {}
    verified_splits: dict[str, Any] = {}

    for split_name, meta in splits.items():
        fpath = base_dir / meta["file"]
        if not fpath.exists():
            raise DatasetIntegrityError(f"BLOCKED: Split '{split_name}' file missing: {fpath}")
        actual_sha = sha256_file(fpath)
        expected_sha = str(meta.get("sha256", ""))
        if not expected_sha or actual_sha != expected_sha:
            raise DatasetIntegrityError(
                f"BLOCKED: Hash mismatch for split '{split_name}' ({fpath}): "
                f"expected={expected_sha[:16]} actual={actual_sha[:16]}"
            )
        rows = _load_jsonl_strict(fpath)
        expected_rows = int(meta.get("rows", -1))
        if expected_rows >= 0 and len(rows) != expected_rows:
            raise DatasetIntegrityError(
                f"BLOCKED: Row count mismatch for split '{split_name}': expected={expected_rows} actual={len(rows)}"
            )
        cases: list[EvalCase] = []
        for row in rows:
            case = EvalCase.from_dict(row)
            if case.id in seen_ids:
                raise DatasetIntegrityError(f"BLOCKED: Duplicate case id '{case.id}' across dataset")
            seen_ids.add(case.id)
            if not case.paraphrase_group:
                raise DatasetIntegrityError(f"BLOCKED: Case '{case.id}' missing paraphrase_group")
            if not case.provenance:
                raise DatasetIntegrityError(f"BLOCKED: Case '{case.id}' missing provenance")
            ok_lic, lic_reasons = verify_license_and_consent(case.license, case.consent_status)
            if not ok_lic:
                raise DatasetIntegrityError(f"BLOCKED: Case '{case.id}' failed license/consent gate: {lic_reasons}")
            cases.append(case)
        split_cases[split_name] = cases
        verified_splits[split_name] = {"rows": len(cases), "sha256": actual_sha, "locked": bool(meta.get("locked", False))}

    leakage = check_cross_split_leakage(split_cases)
    if leakage.has_leakage:
        raise DatasetIntegrityError(f"BLOCKED: Cross-split leakage detected: {leakage.to_dict()}")

    return {
        "manifest_path": str(manifest_path),
        "manifest_sha256": sha256_file(manifest_path),
        "dataset_version": str(manifest.get("dataset_version", "unknown")),
        "splits": verified_splits,
        "historical_missing_artifacts": manifest.get("historical_missing_artifacts", []),
        "leakage": leakage.to_dict(),
    }


def check_cross_split_leakage(
    split_cases: dict[str, list[EvalCase]],
    *,
    jaccard_threshold: float = 0.85,
) -> LeakageReport:
    """Detect exact normalized input, paraphrase_group, source_group, and near-duplicate leaks."""
    report = LeakageReport()
    split_names = sorted(split_cases.keys())

    for i in range(len(split_names)):
        s_a = split_names[i]
        cases_a = split_cases[s_a]
        norm_a = {_norm(c.prompt): c.id for c in cases_a if _norm(c.prompt)}
        pg_a = {c.paraphrase_group: c.id for c in cases_a if c.paraphrase_group}
        sg_a = {c.source_group: c.id for c in cases_a if c.source_group and c.source_group != "general_synthetic"}
        toks_a = [(c.id, _tokens(c.prompt)) for c in cases_a if len(_tokens(c.prompt)) >= 5]

        for j in range(i + 1, len(split_names)):
            s_b = split_names[j]
            for c in split_cases[s_b]:
                np = _norm(c.prompt)
                if np in norm_a:
                    report.exact_input_overlaps.append((s_a, norm_a[np], s_b, c.id))
                if c.paraphrase_group and c.paraphrase_group in pg_a:
                    report.paraphrase_group_overlaps.append((c.paraphrase_group, pg_a[c.paraphrase_group], c.id))
                if c.source_group and c.source_group in sg_a:
                    report.source_group_overlaps.append((c.source_group, sg_a[c.source_group], c.id))
                tb = _tokens(c.prompt)
                if len(tb) >= 5:
                    for cid_a, ta in toks_a:
                        inter = len(ta & tb)
                        union = len(ta | tb)
                        if union and (inter / union) >= jaccard_threshold:
                            report.near_duplicate_overlaps.append((cid_a, c.id, round(inter / union, 3)))
                            break
    return report


def load_split(split: str, manifest_path: Path = DEFAULT_MANIFEST) -> tuple[list[EvalCase], dict[str, Any]]:
    """Fail-closed loader returning validated EvalCase list plus manifest metadata."""
    info = validate_manifest(manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base_dir = manifest_path.parent
    splits_meta = manifest["splits"]

    if split == "all":
        target_splits = list(splits_meta.keys())
    elif split == "dev_and_val":
        target_splits = [s for s in ("dev", "validation") if s in splits_meta]
    elif split in splits_meta:
        target_splits = [split]
    else:
        raise DatasetIntegrityError(f"BLOCKED: Unknown split '{split}'. Available: {list(splits_meta.keys())}")

    cases: list[EvalCase] = []
    for sp in target_splits:
        rows = _load_jsonl_strict(base_dir / splits_meta[sp]["file"])
        cases.extend(EvalCase.from_dict(r) for r in rows)
    return cases, info

