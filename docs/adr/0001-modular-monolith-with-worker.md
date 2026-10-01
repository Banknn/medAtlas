# ADR-0001: Modular monolith with API and worker processes

**Status:** Accepted (2026-10-01, confirmed by the project owner)

## Context
MedAtlas needs clear module boundaries (AGENTS.md §4) and long-running processing (parsing, AI calls,
embeddings). It is built by a small team, mostly by AI agents, and must stay readable and easy to run
locally.

## Decision
One backend codebase organized into domain modules, deployed as two entry points from the same code: an
**API process** (short synchronous work) and a **worker process** (pipeline stages). They communicate
only through the database (ADR-0004). No microservices, message broker, or service mesh.

## Consequences
- One repo, one build, one migration history; cross-module workflows can share a transaction.
- Boundaries are enforced by convention and review (dependency rules in ARCHITECTURE §3.3), not by
  network separation; drift is a risk to watch in reviews.
- Splitting a module out later is possible because modules talk through services and ids.

## Alternatives considered
- **Microservices:** operational cost and distributed-transaction complexity with no present need.
- **Single process doing background work in-request:** model calls and parsing are slow and fail
  independently; blocking the API is not acceptable.
