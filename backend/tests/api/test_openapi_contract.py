"""The committed API contract (openapi/openapi.json) must match what the code generates."""

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "export_openapi.py"


def test_committed_openapi_contract_is_up_to_date() -> None:
    result = subprocess.run(  # noqa: S603  (fixed command, no user input)
        [sys.executable, str(SCRIPT), "--check"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
