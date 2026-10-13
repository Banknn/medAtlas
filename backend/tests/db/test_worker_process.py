"""The worker as a real process: `python -m medatlas worker` runs queued work and stops cleanly."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from medatlas.document.client.blob_store import BlobStore
from medatlas.platform.db import Database
from medatlas.processing.service import run_service
from tests.db.processing_helpers import queue_parse, upload

BACKEND = Path(__file__).resolve().parents[2]
SENTINEL = "SENTINEL-DIAGNOSIS-TEXT"


def _start_worker(database_url: str, storage_dir: Path) -> subprocess.Popen[str]:
    env = {
        **os.environ,
        "MEDATLAS_DATABASE_URL": database_url,
        "MEDATLAS_STORAGE_DIR": str(storage_dir),
        "MEDATLAS_ENV": "test",
    }
    return subprocess.Popen(
        [sys.executable, "-m", "medatlas", "worker"],
        cwd=BACKEND,
        env=env,
        stderr=subprocess.PIPE,
        text=True,
    )


@pytest.mark.parametrize("stop_signal", [signal.SIGTERM, signal.SIGINT])
def test_the_worker_process_runs_queued_work_and_stops_cleanly_when_signalled(
    db: Database,
    store: BlobStore,
    writable_database_url: str,
    storage_dir: Path,
    stop_signal: signal.Signals,
) -> None:
    document = upload(db, store, f"SYNTHETIC. {SENTINEL}\n\nSecond.".encode())
    run = queue_parse(db, document)

    worker = _start_worker(writable_database_url, storage_dir)
    try:
        deadline = time.monotonic() + 30
        while run_service.get_run(db, run.id).status != "succeeded":
            assert worker.poll() is None, "the worker exited before finishing the run"
            assert time.monotonic() < deadline, "the run was not executed in time"
            time.sleep(0.1)
        worker.send_signal(stop_signal)
        _, stderr = worker.communicate(timeout=30)
    finally:
        if worker.poll() is None:
            worker.kill()
            worker.wait()

    assert worker.returncode == 0
    assert '"message": "worker started"' in stderr
    assert '"message": "worker stopped"' in stderr
    assert SENTINEL not in stderr  # the process's own logs carry no document text
