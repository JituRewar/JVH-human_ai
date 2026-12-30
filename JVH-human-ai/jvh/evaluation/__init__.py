"""JVH Human AI reproducible evaluation framework (Phase 03)."""

from jvh.evaluation.schema import (
    ALL_CATEGORIES,
    EvalCase,
    EvalOutcome,
    CaseResult,
    FailureTag,
    HumanRubricDimension,
    HUMAN_RUBRIC_DIMENSIONS,
    RunProvenance,
)
from jvh.evaluation.dataset import (
    DatasetIntegrityError,
    LeakageReport,
    check_cross_split_leakage,
    load_split,
    validate_manifest,
    verify_license_and_consent,
)
from jvh.evaluation.graders import (
    build_human_review_pack,
    create_blinded_ab_pack,
    deterministic_grade,
    legacy_keyword_grade,
)
from jvh.evaluation.provenance import collect_provenance, compute_source_fingerprint

__all__ = [
    "ALL_CATEGORIES",
    "EvalCase",
    "EvalOutcome",
    "CaseResult",
    "FailureTag",
    "HumanRubricDimension",
    "HUMAN_RUBRIC_DIMENSIONS",
    "RunProvenance",
    "DatasetIntegrityError",
    "LeakageReport",
    "check_cross_split_leakage",
    "load_split",
    "validate_manifest",
    "verify_license_and_consent",
    "build_human_review_pack",
    "create_blinded_ab_pack",
    "deterministic_grade",
    "legacy_keyword_grade",
    "collect_provenance",
    "compute_source_fingerprint",
]

