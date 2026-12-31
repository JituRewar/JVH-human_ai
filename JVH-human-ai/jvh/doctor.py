"""Runtime doctor / diagnostic utility for JVH Human AI.

Usage:
    python -m jvh.doctor
    python -m jvh.doctor --offline
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from typing import Any

from .config import DATA_DIR, RuntimeConfig, get_runtime_config, validate_runtime_config

CORE_DEPS = ("ollama", "pydantic", "httpx")
OPTIONAL_UI_DEPS = ("streamlit",)
OPTIONAL_RAG_DEPS = ("faiss", "numpy", "pymupdf", "sentence_transformers")


def _check_imports(names: tuple[str, ...]) -> dict[str, bool]:
    out: dict[str, bool] = {}
    for name in names:
        try:
            importlib.import_module(name)
            out[name] = True
        except Exception:
            out[name] = False
    return out


def run_doctor(*, offline: bool = False, config: RuntimeConfig | None = None) -> dict[str, Any]:
    """Run non-destructive environment, dependency, config, and Ollama diagnostics."""
    errors: list[str] = []
    warnings: list[str] = []

    cfg = config or get_runtime_config()
    core_imports = _check_imports(CORE_DEPS)
    ui_imports = _check_imports(OPTIONAL_UI_DEPS)
    rag_imports = _check_imports(OPTIONAL_RAG_DEPS)

    for dep, ok in core_imports.items():
        if not ok:
            errors.append(f"Missing core dependency: {dep}")
    for dep, ok in ui_imports.items():
        if not ok:
            warnings.append(f"Optional UI dependency missing: {dep}")
    for dep, ok in rag_imports.items():
        if not ok:
            warnings.append(f"Optional RAG dependency missing: {dep}")

    cfg_ok, cfg_errors, cfg_warnings = validate_runtime_config(cfg)
    errors.extend(cfg_errors)
    warnings.extend(cfg_warnings)

    ollama_diag: dict[str, Any] | None = None
    if not offline and cfg_ok and core_imports.get("ollama"):
        try:
            import tempfile
            from pathlib import Path

            from .memory import MemoryStore
            from .pipeline import ConversationalPipeline

            with tempfile.TemporaryDirectory() as td:
                pipe = ConversationalPipeline(
                    config=cfg,
                    memory_store=MemoryStore(db_path=Path(td) / "doctor_probe.db"),
                )
                ollama_diag = pipe.diagnose_runtime(refresh=True)
            if not ollama_diag["ok"]:
                errors.extend(ollama_diag["errors"])
            warnings.extend(ollama_diag["warnings"])
        except Exception as exc:
            errors.append(f"Ollama diagnostic failed: {exc}")

    return {
        "ok": len(errors) == 0,
        "python": sys.version.split()[0],
        "config": cfg.to_provenance_dict(),
        "dependencies": {
            "core": core_imports,
            "ui": ui_imports,
            "rag": rag_imports,
        },
        "data_dir_exists": DATA_DIR.exists(),
        "ollama": ollama_diag,
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="JVH Human AI runtime diagnostics")
    parser.add_argument("--offline", action="store_true", help="Skip live Ollama check")
    parser.add_argument("--json", action="store_true", help="Emit JSON report")
    args = parser.parse_args()

    report = run_doctor(offline=args.offline)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        status = "OK" if report["ok"] else "FAILED"
        print(f"JVH Doctor: {status} (Python {report['python']})")
        cfg = report["config"]
        print(f"  Model: {cfg['model']} | Host: {cfg['ollama_host']} | num_ctx={cfg['num_ctx']} | think={cfg['think_default']}")
        print(f"  Core deps: {report['dependencies']['core']}")
        print(f"  UI deps:   {report['dependencies']['ui']}")
        print(f"  RAG deps:  {report['dependencies']['rag']}")
        if report["ollama"]:
            caps = report["ollama"]["capabilities"]
            print(
                f"  Ollama: installed={caps['installed']} digest={caps['digest'] or 'n/a'} "
                f"quant={caps['quantization'] or 'n/a'} ctx_max={caps['context_length'] or 'n/a'} "
                f"thinking={caps['supports_thinking']}"
            )
        for w in report["warnings"]:
            print(f"  [Warning] {w}")
        for e in report["errors"]:
            print(f"  [Error] {e}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

