"""No endpoint may expose the text of a model's call or the tables that record it.

Until the access-control milestone (M19) raw model output is internal-only: developers read it
with a command or SQL (docs/DATA-MODEL.md section 3.15, rule 2). The contract is what the web app
can reach, so a leak would have to show up in it.

One exception, approved by the project owner on 2026-10-22 (ADR-0022, D4): the provenance view of a
fact may show a *record* of a call it was given the quote of, which is its outcome, reason codes,
token counts, latency, time, and whether its payload is kept. It names exactly two things after the
tables, `payload_state` and `retry_of_invocation_id`, and only in `ProvenanceCallResponse`. It never
carries a payload, an input, a hash, the ids a call was given, or a prompt's text.
"""

import json
from pathlib import Path
from typing import Any

OPENAPI = Path(__file__).resolve().parents[3] / "openapi" / "openapi.json"
# Names of what must stay internal: the sensitive text, and the tables that record AI calls.
FORBIDDEN = ("raw_output", "captured_input", "payload", "invocation", "prompt_version", "eval_")
# What a record of a call must never carry, whatever it is called: the text, its hashes, the ids a
# call was given, and a prompt's text and schema.
NEVER = ("input_hash", "output_hash", "input_ids", "template", "output_schema", "output_chars")
# The only two names that may contain a forbidden word, and the only schema that may have them.
ALLOWED = {"payload_state", "retry_of_invocation_id"}
ALLOWED_IN = "ProvenanceCallResponse"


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
    leaks = sorted(
        {
            name
            for name in names
            for word in FORBIDDEN
            if word in name.lower() and name not in ALLOWED
        }
    )
    assert leaks == []


def test_a_record_of_a_call_never_carries_text_hashes_inputs_or_a_prompt() -> None:
    contract = json.loads(OPENAPI.read_text(encoding="utf-8"))
    names = _names(contract["paths"]) + _names(contract.get("components", {}))
    assert sorted({name for name in names for word in NEVER if word in name.lower()}) == []


def test_the_two_allowed_names_appear_only_in_the_provenance_call_record() -> None:
    contract = json.loads(OPENAPI.read_text(encoding="utf-8"))
    where = {
        schema
        for schema, definition in contract["components"]["schemas"].items()
        if ALLOWED & set(_names(definition))
    }
    assert where == {ALLOWED_IN}
    assert not ALLOWED & set(_names(contract["paths"]))
    properties = set(contract["components"]["schemas"][ALLOWED_IN]["properties"])
    assert properties >= ALLOWED
    assert properties == {
        "id",
        "attempt",
        "retry_of_invocation_id",
        "outcome",
        "reason_codes",
        "input_tokens",
        "output_tokens",
        "latency_ms",
        "payload_state",
        "created_at",
    }


def test_the_contract_is_not_empty_so_the_check_above_means_something() -> None:
    contract = json.loads(OPENAPI.read_text(encoding="utf-8"))
    assert "/api/v1/health" in contract["paths"]
    assert len(_names(contract["paths"])) > 50
