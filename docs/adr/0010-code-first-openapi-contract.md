# ADR-0010: Code-first OpenAPI contract with generated TypeScript types and drift checks

**Status:** Proposed (technology choice made in M1; awaiting confirmation by the project owner)

## Context
ARCHITECTURE section 4 requires an explicit, inspectable API contract between backend and web, with
contract tests, a consistent error shape, and versioning. M1 must decide who owns the contract and how the
frontend consumes it.

## Decision
- **Code-first:** the backend's typed handlers and pydantic models are the source of truth. FastAPI
  generates the OpenAPI 3.1 document.
- The generated document is **committed** at `openapi/openapi.json` (sorted keys, deterministic). A
  backend test fails if the committed file differs from what the code generates; `make api-spec`
  regenerates it.
- The web app **generates** TypeScript types from the committed file with `openapi-typescript`
  (`web/src/core/api/schema.d.ts`, committed) and calls the API through `openapi-fetch`. CI runs
  `pnpm check:api` so the generated types cannot drift from the contract.
- **Versioning:** a URL prefix, `/api/v1`. Breaking changes require `/api/v2`; additive changes do not.
- **Errors:** RFC 9457 `application/problem+json` with a stable `code`; validation errors report field
  location and error type, never the offending value. `operationId`s are set explicitly (for example
  `getHealth`).
- Interactive docs UI is disabled (it loads assets from a CDN); the JSON contract is served at
  `/api/openapi.json` and committed.

## Alternatives considered
- **Contract-first (hand-written OpenAPI, then server stubs):** a stronger review point for the contract,
  but duplicates definitions, and generated server stubs fight the module layout.
- **Generate only at build time, do not commit:** less noise, but the contract becomes invisible in code
  review, which is the opposite of inspectable.
- **Hand-written TypeScript types or shared schemas (zod/tRPC):** couples the frontend to backend
  implementation language or structure; the project wants the frontend independent of backend modules.
- **GraphQL:** more machinery than a resource-oriented API needs (ARCHITECTURE section 14).

## Why
One source of truth that is checked mechanically in both directions: reviewers see contract changes in
pull requests, the backend cannot ship an undocumented change, and the frontend fails to compile when it
uses a shape that no longer exists.

## Consequences
- Every API change touches three generated or committed artifacts (code, `openapi.json`, `schema.d.ts`);
  `make api-spec` does the two derived ones.
- Response and request shapes are only as precise as the pydantic models; `Literal` types become string
  unions in TypeScript.
- Frontend and backend changes to the contract land together in one pull request (monorepo, ADR-0011).

## What would justify revisiting
A second API consumer that needs a contract-first workflow, frequent merge conflicts in the generated
files, or generation tooling that no longer fits our versions.
