"""Provenance, source-tree fingerprinting, and hardware/memory telemetry."""

from __future__ import annotations

import datetime as dt
import hashlib
import os
import platform
import subprocess
from pathlib import Path
from typing import Any

from jvh.config import RuntimeConfig, probe_ollama_runtime
from jvh.evaluation.schema import RunProvenance

ROOT = Path(__file__).resolve().parent.parent.parent


def _read_proc_meminfo() -> dict[str, float]:
    info: dict[str, float] = {}
    meminfo = Path("/proc/meminfo")
    if not meminfo.exists():
        return info
    for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1].isdigit():
            key = parts[0].rstrip(":")
            info[key] = round(int(parts[1]) / 1024.0, 1)  # MiB
    return info


def get_rss_mb() -> float:
    """Current process RSS in MiB (best effort on Linux)."""
    status = Path("/proc/self/status")
    if status.exists():
        for line in status.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("VmRSS:"):
                parts = line.split()
                if len(parts) >= 2 and parts[1].isdigit():
                    return round(int(parts[1]) / 1024.0, 2)
    return 0.0


def get_hardware_info() -> dict[str, Any]:
    mem = _read_proc_meminfo()
    cpu_model = platform.processor() or "unknown"
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break
    return {
        "os": platform.platform(),
        "python": platform.python_version(),
        "cpu_model": cpu_model,
        "cpu_count": os.cpu_count() or 0,
        "mem_total_mb": mem.get("MemTotal", 0.0),
        "mem_available_mb": mem.get("MemAvailable", 0.0),
        "swap_total_mb": mem.get("SwapTotal", 0.0),
        "swap_used_mb": round(mem.get("SwapTotal", 0.0) - mem.get("SwapFree", 0.0), 1),
    }


def get_git_info(repo_root: Path = ROOT) -> dict[str, Any]:
    """Robustly resolve Git root, HEAD SHA, and dirty status across normal repos and worktrees.

    Never assumes `.git` is a direct child of `repo_root`, and never fabricates provenance.
    """
    unavailable = {
        "git_commit": "unavailable",
        "git_root": "unavailable",
        "git_dirty": None,
        "git_status": "unavailable",
    }
    try:
        toplevel = subprocess.check_output(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=str(repo_root),
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=str(repo_root),
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
        if not toplevel or not commit:
            return unavailable
        porcelain = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=str(toplevel),
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=10,
        )
        dirty = bool(porcelain.strip())
        return {
            "git_commit": commit,
            "git_root": toplevel,
            "git_dirty": dirty,
            "git_status": "dirty" if dirty else "clean",
        }
    except Exception:
        return unavailable


def get_git_commit(repo_root: Path = ROOT) -> str:
    """Return full HEAD commit SHA or 'unavailable' (supports nested dirs and worktrees)."""
    return str(get_git_info(repo_root)["git_commit"])


def compute_source_fingerprint(repo_root: Path = ROOT) -> str:
    """Deterministic SHA-256 fingerprint of active JVH source files."""
    h = hashlib.sha256()
    targets: list[Path] = []
    for name in ("app.py", "main.py", "rag.py", "retrieval.py"):
        p = repo_root / name
        if p.exists():
            targets.append(p)
    jvh_dir = repo_root / "jvh"
    if jvh_dir.exists():
        for p in sorted(jvh_dir.rglob("*.py")):
            if "__pycache__" not in p.parts:
                targets.append(p)
    for p in sorted(set(targets)):
        rel = p.relative_to(repo_root).as_posix()
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(p.read_bytes())
        h.update(b"\0")
    return h.hexdigest()[:16]


def collect_provenance(
    runner_mode: str,
    config: RuntimeConfig,
    split: str,
    dataset_version: str,
    dataset_manifest_sha256: str,
    prompt_config: str,
    *,
    repeats: int = 1,
    seed: int | None = None,
    probe_ollama: bool = True,
    eval_version: str = "phase03.1",
    rubric_version: str = "jvh_rubric_v2",
    grader_version: str = "hybrid_v2",
    aggregation_method: str = "case_level_mean",
    num_predict: int | None = None,
    temperature: float | None = None,
) -> RunProvenance:
    digest = "unavailable"
    quant = "unavailable"
    param_size = "unavailable"
    ctx_len = 0
    if probe_ollama and runner_mode != "stub":
        try:
            import ollama

            client = ollama.Client(host=config.ollama_host, timeout=config.request_timeout_s)
            caps = probe_ollama_runtime(client, config.model_name)
            if caps.installed:
                digest = caps.digest or "unknown"
                quant = caps.quantization or "unknown"
                param_size = caps.parameter_size or "unknown"
                ctx_len = int(caps.context_length or 0)
        except Exception:
            digest = "probe_failed"
            quant = "probe_failed"
    elif runner_mode == "stub":
        digest = "stub_no_model"
        quant = "stub"
        param_size = "0B"

    git_info = get_git_info()
    return RunProvenance(
        runner_mode=runner_mode,
        model_name=config.model_name if runner_mode != "stub" else "stub:deterministic",
        model_digest=digest,
        quantization=quant,
        parameter_size=param_size,
        context_length=ctx_len,
        ollama_host=config.ollama_host if runner_mode != "stub" else "offline",
        num_ctx=config.num_ctx,
        think_default=config.think_default,
        repeat_penalty=config.repeat_penalty,
        request_timeout_s=config.request_timeout_s,
        git_commit=git_info["git_commit"],
        git_root=git_info["git_root"],
        git_dirty=git_info["git_dirty"],
        git_status=git_info["git_status"],
        source_fingerprint=compute_source_fingerprint(),
        dataset_version=dataset_version,
        dataset_manifest_sha256=dataset_manifest_sha256,
        split=split,
        prompt_config=prompt_config,
        hardware=get_hardware_info(),
        timestamp_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
        seed=seed,
        repeats=repeats,
        eval_version=eval_version,
        rubric_version=rubric_version,
        grader_version=grader_version,
        aggregation_method=aggregation_method,
        num_predict=num_predict,
        temperature=temperature,
    )
