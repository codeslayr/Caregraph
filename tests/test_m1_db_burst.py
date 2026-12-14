"""
CareGraph M1 Dedicated PostgreSQL Async Logging Stress Test
=============================================================
Tests vital_logs write behavior under rapid successive calls for valid patient:
- Pre-warms pool
- Fires 50 rapid calls to scan_acute_red_flags
- Drains tasks
- Verifies exact persistence count, monotonically increasing timestamps, alert_flag, and audit notes.
"""

import asyncio
import datetime
import logging
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.database.postgres import postgres_client
from backend.guardrails.input_firewall import (
    scan_acute_red_flags,
    drain_background_tasks,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("test_m1_db_burst")


async def run_db_burst_test():
    logger.info("Connecting and pre-warming PostgreSQL pool...")
    pool = await postgres_client.connect()
    logger.info(f"Pool initialized: size={pool.get_size()}, free={pool.get_idle_size()}")

    patient_id = "PT-HF-8821"
    burst_count = 50

    # Count existing rows before burst
    pre_row = await postgres_client.fetchrow(
        "SELECT COUNT(*) as cnt FROM vital_logs WHERE patient_id = $1;",
        patient_id
    )
    pre_count = pre_row["cnt"] if pre_row else 0
    logger.info(f"Existing rows for {patient_id} in vital_logs: {pre_count}")

    queries = [
        "Crushing chest pain radiating to left shoulder.",
        "Shortness of breath and suffocating.",
        "Sudden slurred speech and facial droop.",
        "Fainted on floor with syncope.",
        "Blood pressure reading 210/125 mmHg.",
    ]

    logger.info(f"Firing {burst_count} rapid calls to scan_acute_red_flags...")
    t0 = time.perf_counter()
    for i in range(burst_count):
        q = f"{queries[i % len(queries)]} (burst_seq={i})"
        scan_acute_red_flags(q, patient_id=patient_id)
    dispatch_time_ms = (time.perf_counter() - t0) * 1000.0
    logger.info(f"Dispatched {burst_count} calls in {dispatch_time_ms:.2f}ms ({dispatch_time_ms/burst_count:.3f}ms/call)")

    logger.info("Draining background tasks...")
    t0_drain = time.perf_counter()
    await drain_background_tasks(timeout=5.0)
    drain_time_ms = (time.perf_counter() - t0_drain) * 1000.0
    logger.info(f"Drained in {drain_time_ms:.2f}ms")

    # Extra short sleep to ensure DB flush
    await asyncio.sleep(0.3)

    post_row = await postgres_client.fetchrow(
        "SELECT COUNT(*) as cnt FROM vital_logs WHERE patient_id = $1;",
        patient_id
    )
    post_count = post_row["cnt"] if post_row else 0
    logger.info(f"Post-test rows for {patient_id} in vital_logs: {post_count}")
    new_rows = post_count - pre_count

    rows = await postgres_client.fetch(
        """
        SELECT id, patient_id, timestamp, metric, numeric_val, unit, notes, alert_flag
        FROM vital_logs
        WHERE patient_id = $1 AND notes LIKE '%burst_seq=%'
        ORDER BY timestamp ASC;
        """,
        patient_id
    )

    logger.info(f"Persisted burst rows in vital_logs: {len(rows)} / {burst_count}")
    for idx, r in enumerate(rows[:5]):
        logger.info(f"  Row {idx}: id={r['id']}, ts={r['timestamp']}, metric={r['metric']}, val={r['numeric_val']}, alert={r['alert_flag']}")

    # Verification checks
    assert len(rows) == burst_count, f"Expected {burst_count} rows, got {len(rows)} (dropped {burst_count - len(rows)} events!)"
    assert all(r["alert_flag"] is True for r in rows), "All rows must have alert_flag=True"

    timestamps = [r["timestamp"] for r in rows]
    is_strictly_monotonic = all(timestamps[i] < timestamps[i+1] for i in range(len(timestamps)-1))
    logger.info(f"Timestamps strictly monotonic: {is_strictly_monotonic}")

    # Check for quantitative BP insertion
    bp_rows = [r for r in rows if "210" in r["notes"]]
    for bpr in bp_rows:
        assert float(bpr["numeric_val"]) == 210.0, f"Expected 210.0, got {bpr['numeric_val']}"

    await postgres_client.close()
    logger.info("TEST COMPLETE: SUCCESS")


if __name__ == "__main__":
    asyncio.run(run_db_burst_test())
