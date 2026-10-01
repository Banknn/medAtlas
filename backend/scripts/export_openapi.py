"""Write the API contract to openapi/openapi.json (the committed, inspectable contract).

Usage: uv run python scripts/export_openapi.py [--check]
With --check, exit non-zero if the committed file differs from what the code generates.
"""

import json
import sys
from pathlib import Path

from medatlas.app import create_app
from medatlas.platform.config import Settings

CONTRACT_PATH = Path(__file__).resolve().parents[2] / "openapi" / "openapi.json"


def generate() -> str:
    # The database URL is never used: building the app does not connect.
    app = create_app(Settings(database_url="postgresql://unused@localhost/unused"))
    return json.dumps(app.openapi(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> int:
    generated = generate()
    if "--check" in sys.argv:
        if not CONTRACT_PATH.exists() or CONTRACT_PATH.read_text() != generated:
            print(f"{CONTRACT_PATH} is out of date. Run: make api-spec", file=sys.stderr)
            return 1
        return 0
    CONTRACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONTRACT_PATH.write_text(generated)
    print(f"wrote {CONTRACT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
