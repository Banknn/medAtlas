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
import re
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


def _modules_imported_by(module: str) -> dict[str, set[str]]:
    """For one module, the other modules it imports, mapped to the files that import them."""
    found: dict[str, set[str]] = {}
    for path in sorted((PACKAGE / module).rglob("*.py")):
        for imported in _imports(path):
            parts = imported.split(".")
            if parts[0] == "medatlas" and len(parts) > 1 and parts[1] != module:
                found.setdefault(parts[1], set()).add(str(path.relative_to(PACKAGE)))
    return found


def test_fact_depends_only_on_platform() -> None:
    """Facts are stored and read by the `fact` module alone; it knows nothing about who produces
    them (extraction) or about documents beyond ids. Producers call it, so if it imported one of
    them there would be a cycle (docs/ARCHITECTURE.md section 3.3, ADR-0015).
    """
    assert set(_modules_imported_by("fact")) <= {"platform"}


def test_extraction_depends_only_on_the_modules_it_coordinates() -> None:
    """Extraction reads a parse (document), asks a model (ai), stores facts (fact), maps their
    wording to concepts (terminology), and runs as stages (processing). It does not reach into
    subjects, evaluation, or synthetic data.
    """
    allowed = {"ai", "document", "fact", "processing", "terminology", "platform"}
    assert set(_modules_imported_by("extraction")) <= allowed


def test_the_only_thing_document_takes_from_fact_is_the_reassignment_check() -> None:
    """A document may not change subject once facts cite it (ADR-0005), so the assignment service
    asks `fact` whether any do. Nothing else in `document` may depend on `fact`.
    """
    files = _modules_imported_by("document").get("fact", set())
    assert files <= {"document/service/assignment_service.py"}


def test_document_does_not_depend_on_extraction() -> None:
    """The extraction endpoint lives in `extraction`, not `document`, to keep this one-way."""
    assert "extraction" not in _modules_imported_by("document")


def test_verification_depends_only_on_what_it_decides_and_names_a_document_type() -> None:
    """A reviewer's decision asks the `fact` service to move a fact (ADR-0018) or the `terminology`
    service to move a mapping (ADR-0020). It reads no document code: the one import is the name of
    a document type in a response, a type.
    """
    imported = _modules_imported_by("verification")
    assert set(imported) <= {"fact", "terminology", "platform", "document"}
    assert imported.get("document", set()) <= {"verification/type/verification.py"}


def test_no_module_but_provenance_depends_on_verification() -> None:
    """Facts do not know who decides them (ARCHITECTURE section 3.3: `verification` -> `fact`).

    The one reader is `provenance`, which asks for a fact's decisions and revisions to show its
    history (ADR-0022, D1). It only reads, and only in the three files that assemble the view.
    """
    violations = []
    for module_dir in sorted(
        p for p in PACKAGE.iterdir() if p.is_dir() and p.name not in {"verification", "provenance"}
    ):
        if "verification" in _modules_imported_by(module_dir.name):
            violations.append(module_dir.name)
    assert not violations, violations
    assert _modules_imported_by("provenance").get("verification", set()) <= {
        "provenance/service/provenance_service.py",
        "provenance/controller/provenance_controller.py",
        "provenance/type/provenance.py",
    }


def test_terminology_depends_only_on_platform_and_the_fact_types() -> None:
    """Coding systems and mappings are stored and read by `terminology` alone. It takes the names
    of a fact's mappable fields from the `fact` types and nothing else from any module, so
    `extraction` and `verification` can call it without a cycle (ADR-0020).
    """
    imported = _modules_imported_by("terminology")
    assert set(imported) <= {"fact", "platform"}
    assert all(path.startswith("terminology/type/") for path in imported.get("fact", set()))


def test_no_module_but_extraction_and_verification_depends_on_terminology() -> None:
    """Normalizing is a stage of `extraction`; deciding a mapping is `verification`'s."""
    importers = {
        module_dir.name
        for module_dir in PACKAGE.iterdir()
        if module_dir.is_dir()
        and module_dir.name != "terminology"
        and "terminology" in _modules_imported_by(module_dir.name)
    }
    assert importers <= {"extraction", "verification"}


def test_timeline_reads_facts_and_names_a_subject_and_nothing_else() -> None:
    """A timeline is a read of facts (DATA-MODEL 3.8); it owns no table. It asks `fact` for them
    and `subject` whether the subject exists, and imports no other module (ADR-0021).
    """
    assert set(_modules_imported_by("timeline")) <= {"fact", "subject", "platform"}


def test_no_module_depends_on_timeline() -> None:
    """Facts do not know who reads them in time order (ARCHITECTURE section 3.3)."""
    violations = []
    for module_dir in sorted(
        p for p in PACKAGE.iterdir() if p.is_dir() and p.name not in {"timeline", "__pycache__"}
    ):
        if "timeline" in _modules_imported_by(module_dir.name):
            violations.append(module_dir.name)
    assert not violations, violations


def test_provenance_reads_through_five_modules_and_depends_on_no_other() -> None:
    """The chain of a fact crosses `fact`, `document`, `processing`, `ai`, and `verification`, and
    `provenance` assembles it through their services (ADR-0022, D1). It owns no table, so it
    imports no other domain module: not `extraction`, `timeline`, `terminology`, or `subject`.
    """
    assert set(_modules_imported_by("provenance")) <= {
        "fact",
        "document",
        "processing",
        "ai",
        "verification",
        "platform",
    }


def test_no_module_depends_on_provenance() -> None:
    """A fact does not know who reads its history (ARCHITECTURE section 3.3)."""
    violations = []
    for module_dir in sorted(
        p for p in PACKAGE.iterdir() if p.is_dir() and p.name not in {"provenance", "__pycache__"}
    ):
        if "provenance" in _modules_imported_by(module_dir.name):
            violations.append(module_dir.name)
    assert not violations, violations


def test_provenance_writes_nothing() -> None:
    """The module is a read: no statement in it changes a row, and no migration is its own."""
    writes = re.compile(
        r"\b(INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|TRUNCATE|DROP\s+TABLE|ALTER\s+TABLE)\b",
        re.IGNORECASE,
    )
    violations = [
        str(path.relative_to(PACKAGE))
        for path in sorted((PACKAGE / "provenance").rglob("*.py"))
        if writes.search(path.read_text())
    ]
    assert not violations, violations
    migrations = PACKAGE.parents[1] / "migrations"
    assert not [p.name for p in migrations.glob("*.sql") if "provenance" in p.name.lower()]


def test_synthetic_calls_subject_and_document_and_names_the_golden_types() -> None:
    """The generator is a client like any other (ARCHITECTURE section 3.2): it makes subjects and
    documents through their services. The answer key it writes has the shape of the golden file, so
    it takes the *types* of that file from `extraction` and nothing else from it (ADR-0023)."""
    imported = _modules_imported_by("synthetic")
    assert set(imported) <= {"subject", "document", "extraction", "platform"}
    assert imported.get("extraction", set()) <= {
        "synthetic/type/generator.py",
        "synthetic/service/documents.py",
        "synthetic/service/generator.py",
        "synthetic/service/times.py",
    }
    for path in sorted((PACKAGE / "synthetic").rglob("*.py")):
        for name in _imports(path):
            if name.startswith("medatlas.extraction"):
                assert name.startswith("medatlas.extraction.type"), f"{path.name} imports {name}"


def test_no_module_depends_on_synthetic() -> None:
    """Nothing that stores, reads, or checks data knows where invented data came from; the entry
    points (`app`, `__main__`) wire the generator in."""
    violations = []
    for module_dir in sorted(
        p for p in PACKAGE.iterdir() if p.is_dir() and p.name not in {"synthetic", "__pycache__"}
    ):
        if "synthetic" in _modules_imported_by(module_dir.name):
            violations.append(module_dir.name)
    assert not violations, violations


def test_the_pipeline_does_not_import_the_generator_or_its_answer_key_reader() -> None:
    """`extraction` produces facts; it must not reach into synthetic data or evaluation."""
    assert "synthetic" not in _modules_imported_by("extraction")
    assert "evaluation" not in _modules_imported_by("extraction")
    assert "search" not in _modules_imported_by("extraction")


def test_search_reads_documents_facts_and_subjects_and_depends_on_no_other() -> None:
    """Search is chunks of documents and a read of facts (ADR-0024), and, since M12, their
    embeddings. It reads parses through `document`, finds facts through `fact`, asks `subject`
    whether a subject exists, queues and runs its stages through `processing`, and uses the
    embedding contract and its reply checks of `ai` (ARCHITECTURE section 3.3, ADR-0025). It knows
    nothing of answer keys: the retrieval evaluation that reads one is in `evaluation`, which calls
    search.
    """
    assert set(_modules_imported_by("search")) <= {
        "ai",
        "document",
        "fact",
        "subject",
        "processing",
        "platform",
    }


def test_the_retrieval_evaluation_reads_the_key_and_calls_search_and_nothing_more() -> None:
    """The evaluation is the one place that reads an answer key (ADR-0023); it runs the pipeline
    through `search`'s services and takes the key's shape and reader from `extraction`."""
    assert set(_modules_imported_by("evaluation")) <= {
        "ai",
        "extraction",
        "search",
        "fact",
        "platform",
    }


def test_no_module_but_evaluation_depends_on_search() -> None:
    """Documents and facts do not know who finds them (ARCHITECTURE section 3.3), and `document`
    asks `processing`, not `search`, whether a version has been chunked, so there is no cycle. The
    evaluation runs search to measure it."""
    violations = []
    for module_dir in sorted(
        p
        for p in PACKAGE.iterdir()
        if p.is_dir() and p.name not in {"search", "evaluation", "__pycache__"}
    ):
        if "search" in _modules_imported_by(module_dir.name):
            violations.append(module_dir.name)
    assert not violations, violations


def test_the_internal_multi_subject_variants_are_reached_by_the_evaluation_only() -> None:
    """ADR-0025 D9: the internal variants are unreachable from the API. The evaluation asks every
    query across the subjects of a batch through `multi_subject_search`, which reads through
    `semantic_multi_repo`; no controller, no `app`, and no other service imports either."""
    internal = (
        "medatlas.search.service.multi_subject_search",
        "medatlas.search.repo.semantic_multi_repo",
    )
    importers = sorted(
        path.relative_to(PACKAGE).as_posix()
        for path in PACKAGE.rglob("*.py")
        if any(name.startswith(internal) for name in _imports(path))
    )
    assert importers == [
        "evaluation/service/retrieval_eval.py",
        "search/service/multi_subject_search.py",
    ]


def test_search_writes_its_own_tables_and_no_other() -> None:
    """The module owns `text_chunk` and `embedding` (DATA-MODEL 3.16) and writes nothing else: it
    finds facts and never changes one."""
    writes = re.compile(
        r"\b(INSERT\s+INTO|UPDATE|DELETE\s+FROM|TRUNCATE|DROP\s+TABLE|ALTER\s+TABLE)\s+(\w+)",
        re.IGNORECASE,
    )
    tables = {
        match.group(2).lower()
        for path in sorted((PACKAGE / "search").rglob("*.py"))
        for match in writes.finditer(path.read_text())
    }
    assert tables <= {"text_chunk", "embedding"}, tables
