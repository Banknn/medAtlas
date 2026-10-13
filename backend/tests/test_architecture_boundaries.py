"""Mechanical checks of the layer rules in docs/ARCHITECTURE.md section 3.3.

Rules enforced:
- controller -> service -> repo. Controllers never import repos; services never import controllers;
  repos never import services or controllers; types import no other layer.
- `client` (adapters for external I/O such as file storage, docs/ARCHITECTURE.md section 3.1) may be
  used by services, and handed to them by controllers, but imports no repo, service, or controller.
- Services contain no HTTP concerns (no fastapi/starlette imports).
- A module never imports another module's repo (cross-module access goes through services).
"""

import ast
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "medatlas"
LAYERS = ("type", "repo", "service", "controller", "client")
FORBIDDEN_LAYERS = {
    "type": {"repo", "service", "controller", "client"},
    "repo": {"service", "controller", "client"},
    "service": {"controller"},
    "controller": {"repo"},
    "client": {"repo", "service", "controller"},
}
HTTP_LIBRARIES = {"fastapi", "starlette"}


def _layer_files() -> list[tuple[str, str, Path]]:
    found = []
    for module_dir in sorted(
        p for p in PACKAGE.iterdir() if p.is_dir() and p.name != "__pycache__"
    ):
        for layer in LAYERS:
            for path in (
                sorted((module_dir / layer).glob("*.py")) if (module_dir / layer).is_dir() else []
            ):
                if path.name != "__init__.py":
                    found.append((module_dir.name, layer, path))
    return found


def _imports(path: Path) -> list[str]:
    names: list[str] = []
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.append(node.module)
            names.extend(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def test_there_are_layer_files_to_check() -> None:
    assert any(layer == "controller" for _, layer, _ in _layer_files())


def test_layers_only_depend_downwards() -> None:
    violations = []
    for module, layer, path in _layer_files():
        for imported in _imports(path):
            parts = imported.split(".")
            if parts[0] != "medatlas" or len(parts) < 4:
                continue
            _, other_module, other_layer = parts[:3]
            if other_layer in FORBIDDEN_LAYERS[layer]:
                violations.append(f"{path.relative_to(PACKAGE)} ({layer}) imports {imported}")
            if other_layer == "repo" and other_module != module:
                violations.append(
                    f"{path.relative_to(PACKAGE)} imports another module's repo: {imported}"
                )
    assert not violations, "\n".join(violations)


def test_services_and_repos_contain_no_http_concerns() -> None:
    violations = []
    for _, layer, path in _layer_files():
        if layer in {"service", "repo", "type", "client"}:
            for imported in _imports(path):
                # pydantic response models in type/ are allowed; HTTP frameworks are not
                if imported.split(".")[0] in HTTP_LIBRARIES:
                    violations.append(f"{path.relative_to(PACKAGE)} imports {imported}")
    assert not violations, "\n".join(violations)


def test_processing_depends_only_on_platform() -> None:
    """The worker runs stages it knows nothing about; the entry point gives it their handlers.

    `processing` is called by the modules that need work done, so if it imported one of them there
    would be a cycle (docs/ARCHITECTURE.md section 3.3, ADR-0013).
    """
    allowed = {"processing", "platform"}
    violations = []
    for path in sorted((PACKAGE / "processing").rglob("*.py")):
        for imported in _imports(path):
            parts = imported.split(".")
            if parts[0] == "medatlas" and len(parts) > 1 and parts[1] not in allowed:
                violations.append(f"{path.relative_to(PACKAGE)} imports {imported}")
    assert not violations, "\n".join(violations)


def test_ai_depends_only_on_platform() -> None:
    """The `ai` module is generic: it knows prompts, schemas, calls, and records, and nothing about
    medicine, documents, or evaluation. Domain modules give it prompts and use its services, so if
    it imported one of them there would be a cycle (docs/ARCHITECTURE.md section 3.3, ADR-0014).
    """
    allowed = {"ai", "platform"}
    violations = []
    for path in sorted((PACKAGE / "ai").rglob("*.py")):
        for imported in _imports(path):
            parts = imported.split(".")
            if parts[0] == "medatlas" and len(parts) > 1 and parts[1] not in allowed:
                violations.append(f"{path.relative_to(PACKAGE)} imports {imported}")
    assert not violations, "\n".join(violations)


def test_only_the_ai_clients_know_how_a_provider_is_reached() -> None:
    """Providers are reached through the interface in `ai/type`; nothing else names an adapter.

    Services depend on the `Provider` protocol. The entry point (`__main__`) and tests choose the
    adapter, so no `service` or `controller` may import `medatlas.ai.client`.
    """
    violations = []
    for _, layer, path in _layer_files():
        if layer in {"service", "controller", "repo", "type"}:
            for imported in _imports(path):
                if imported.startswith("medatlas.ai.client"):
                    violations.append(f"{path.relative_to(PACKAGE)} imports {imported}")
    assert not violations, "\n".join(violations)


def test_no_module_imports_a_model_provider_sdk() -> None:
    """No SDK is a dependency yet; when one is added it may be imported only in `ai/client`."""
    sdks = {"anthropic", "openai", "google", "cohere", "mistralai", "langchain", "litellm"}
    violations = []
    for path in sorted(PACKAGE.rglob("*.py")):
        if (PACKAGE / "ai" / "client") in path.parents:
            continue
        for imported in _imports(path):
            if imported.split(".")[0] in sdks:
                violations.append(f"{path.relative_to(PACKAGE)} imports {imported}")
    assert not violations, "\n".join(violations)
