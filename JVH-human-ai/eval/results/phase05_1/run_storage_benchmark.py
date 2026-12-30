"""Reproducible Phase 05.1 Storage & Authorization Benchmark (Synthetic Temp DBs Only).

Saves raw JSON output to `eval/results/phase05_1/storage_benchmark_v3.json`.
Never touches `data/memory.db`.
"""

from __future__ import annotations

import json
import os
import platform
import sqlite3
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jvh.memory import (  # noqa: E402
    SCHEMA_VERSION,
    MemoryQuery,
    MemoryScope,
    MemoryStore,
)


def _pct95(vals: list[float]) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, int(0.95 * len(s)))
    return s[idx]


def run_benchmark(n_rows: int = 1000) -> dict:
    with tempfile.TemporaryDirectory(prefix="jvh_p051_bench_") as td:
        db_path = Path(td) / f"bench_v3_{n_rows}.db"
        store = MemoryStore(db_path=db_path)
        sc = MemoryScope(user_id="bench_user", profile_id="bench_prof", conversation_id="bench_conv", project_id="proj_1")
        store.set_consent(sc, allow_facts=True, allow_checkpoints=True, allow_messages=False)

        # Write benchmark (authorized facts)
        write_ms: list[float] = []
        t0 = time.perf_counter()
        for i in range(n_rows):
            s = time.perf_counter()
            store.put_fact(sc, f"k_{i:04d}", f"synthetic_value_{i}", op_id=f"op_{i:04d}")
            write_ms.append((time.perf_counter() - s) * 1000.0)
        write_total_ms = (time.perf_counter() - t0) * 1000.0

        # Idempotent replay benchmark (100 replays)
        replay_ms: list[float] = []
        for i in range(min(100, n_rows)):
            s = time.perf_counter()
            r = store.put_fact(sc, f"k_{i:04d}", f"synthetic_value_{i}", op_id=f"op_{i:04d}")
            assert r.status == "replayed", f"Expected replayed, got {r.status}"
            replay_ms.append((time.perf_counter() - s) * 1000.0)

        # Read benchmark (scoped authorized reads)
        read_ms: list[float] = []
        for i in range(n_rows):
            s = time.perf_counter()
            recs = store.query_facts(MemoryQuery(scope=sc, keys=(f"k_{i:04d}",)))
            assert len(recs) == 1
            read_ms.append((time.perf_counter() - s) * 1000.0)

        # Authorization check overhead (authorize_channel)
        auth_ms: list[float] = []
        for _ in range(200):
            s = time.perf_counter()
            ok, _cv = store.authorize_channel(sc, "allow_facts", request_permission=True)
            assert ok
            auth_ms.append((time.perf_counter() - s) * 1000.0)

        # Checkpoint save + restart restore
        cp_save = store.save_checkpoint(sc, {"turn": 5, "pending": "summary"})
        assert cp_save.ok
        restarted = MemoryStore(db_path=db_path)
        cp_rest = restarted.restore_checkpoint(sc)
        assert cp_rest.ok and cp_rest.data.state_data["turn"] == 5

        # Isolation check
        other_sc = MemoryScope(user_id="bench_other", profile_id="bench_prof", conversation_id="bench_conv", project_id="proj_1")
        store.set_consent(other_sc, allow_facts=True, allow_checkpoints=True)
        assert store.query_facts(MemoryQuery(scope=other_sc)) == []
        assert restarted.restore_checkpoint(other_sc).status == "not_found"

        # 8 workers x 25 ops concurrency stress
        errs: list[str] = []
        ct0 = time.perf_counter()

        def worker(tid: int) -> None:
            try:
                ws = MemoryScope(user_id=f"cw_{tid}", profile_id="p", conversation_id=f"c_{tid}", project_id=f"proj_{tid}")
                store.set_consent(ws, allow_facts=True, allow_checkpoints=True)
                for j in range(25):
                    store.put_fact(ws, f"k{j}", f"v{j}", op_id=f"cw_{tid}_{j}")
                    store.save_checkpoint(ws, {"j": j}, op_id=f"cw_{tid}_{j}")
                    _ = store.query_facts(MemoryQuery(scope=ws, keys=(f"k{j}",)))
            except Exception as exc:
                errs.append(f"t{tid}: {type(exc).__name__}: {exc}")

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        conc_ms = (time.perf_counter() - ct0) * 1000.0

        disk_bytes = db_path.stat().st_size
        wal_path = Path(f"{db_path}-wal")
        wal_bytes = wal_path.stat().st_size if wal_path.exists() else 0

    return {
        "n_rows": n_rows,
        "schema_version": SCHEMA_VERSION,
        "sqlite_version": sqlite3.sqlite_version,
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "write_total_ms": round(write_total_ms, 2),
        "write_median_ms": round(statistics.median(write_ms), 4),
        "write_p95_ms": round(_pct95(write_ms), 4),
        "replay_median_ms": round(statistics.median(replay_ms), 4),
        "read_median_ms": round(statistics.median(read_ms), 4),
        "read_p95_ms": round(_pct95(read_ms), 4),
        "auth_check_median_ms": round(statistics.median(auth_ms), 4),
        "auth_check_p95_ms": round(_pct95(auth_ms), 4),
        "concurrency_8x25_ms": round(conc_ms, 2),
        "concurrency_8x25_errors": len(errs),
        "isolation_verified": True,
        "restart_restore_verified": True,
        "disk_db_kb": round(disk_bytes / 1024.0, 2),
        "disk_wal_kb": round(wal_bytes / 1024.0, 2),
    }


def main() -> None:
    out_dir = ROOT / "eval" / "results" / "phase05_1"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = {
        "benchmark_name": "phase05_1_authoritative_memory_v3",
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "notes": "Synthetic temp DBs only. Real data/memory.db untouched. Measures Schema v3 with fail-closed auth, WAL set once, op+payload idempotency, and project/doc-scoped checkpoints.",
        "runs": [run_benchmark(100), run_benchmark(1000)],
    }
    out_path = out_dir / "storage_benchmark_v3.json"
    out_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()
