"""No endpoint may expose the record of an AI call or the text of a model's reply.

Until the access-control milestone (M19) raw model output is internal-only: developers read it
with a command or SQL (docs/DATA-MODEL.md section 3.15, rule 2). The contract is what the web app
can reach, so a leak would have to show up in it.
"""

import json
from pathlib import Path
from typing import Any

OPENAPI = Path(__file__).resolve().parents[3] / "openapi" / "openapi.json"
# Names of what must stay internal: the sensitive text, and the tables that record AI calls.
FORBIDDEN = ("raw_output", "captured_input", "payload", "invocation", "prompt_version", "eval_")


def _names(node: Any) -> list[str]:
    """Every path, schema name, and property name in the contract."""
    found: list[str] = []
    if isinstance(node, dict):
        for key, value in node.items():
            found.append(str(key))
            found.extend(_names(value))
    elif isinstance(node, list):
        for item in node:
            found.extend(_names(item))
    return found


def test_the_api_contract_has_no_ai_call_records_or_model_text() -> None:
    contract = json.loads(OPENAPI.read_text(encoding="utf-8"))
    names = _names(contract["paths"]) + _names(contract.get("components", {}))
    leaks = sorted({name for name in names for word in FORBIDDEN if word in name.lower()})
    assert leaks == []


def test_the_contract_is_not_empty_so_the_check_above_means_something() -> None:
    contract = json.loads(OPENAPI.read_text(encoding="utf-8"))
    assert "/api/v1/health" in contract["paths"]
    assert len(_names(contract["paths"])) > 50
