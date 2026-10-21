import { HttpResponse, http } from "msw";
import type { components } from "@/core/api/schema";
import { apiPath, page, problem } from "./fixtures";
import { server } from "./server";

type Schemas = components["schemas"];
type Mapping = Schemas["MappingResponse"];
type State = Mapping["verification_state"];
type Fact = Schemas["ConditionFactResponse"];
type Decision = Schemas["MappingDecisionResponse"];

export interface FakeMappingEntry {
  mapping: Mapping;
  fact: Fact;
  /**
   * The number of the mapping's latest decision, or null if nobody has decided it. Like the real
   * API it is served on the review item and nowhere on the mapping.
   */
  decisionNumber: number | null;
  /** The prompt of the run, for a mapping a model suggested. */
  prompt: { name: string; version: number } | null;
  decisions: Decision[];
}

export interface FakeMappingReview {
  entries: Map<string, FakeMappingEntry>;
  /** Every decision request the fake received, as sent. */
  requests: { mappingId: string; body: Schemas["MappingDecisionRequest"] }[];
  listRequests: URLSearchParams[];
  /** Set to refuse the next decision with this problem instead of applying it. */
  refuseNext: { status: number; code: string } | undefined;
}

const DOCUMENT = {
  document_id: "d-1",
  version_id: "v-1",
  file_name: "note.txt",
  document_type: "note" as const,
  subject_label: "SYN-0001",
};

const TRANSITIONS: Record<string, Partial<Record<State, State>>> = {
  verify: { unverified: "verified" },
  reject: { unverified: "rejected" },
  reopen: { verified: "unverified", rejected: "unverified" },
};

const PRIORITY: Record<Mapping["method"], number> = { ai_suggested: 0, rule: 1, exact: 2 };

/**
 * A fake of the mapping review endpoints that behaves like the real ones: the same state machine
 * (no correction), the same conflict rule (`expected_decision_number`), the same reason rule, and a
 * queue that puts what a model suggested first. Tests read what was sent from `requests`.
 */
export function serveMappingReview(
  initial: { mapping: Mapping; fact: Fact; decisionNumber?: number }[],
  options: { pageSize?: number } = {},
): FakeMappingReview {
  const pageSize = options.pageSize ?? 25;
  const state: FakeMappingReview = {
    entries: new Map(),
    requests: [],
    listRequests: [],
    refuseNext: undefined,
  };
  for (const { mapping, fact, decisionNumber } of initial) {
    state.entries.set(mapping.id, {
      mapping,
      fact,
      decisionNumber: decisionNumber ?? null,
      prompt: mapping.method === "ai_suggested" ? { name: "suggest_concepts", version: 1 } : null,
      decisions: [],
    });
  }
  const item = (entry: FakeMappingEntry) => ({
    mapping: entry.mapping,
    decision_number: entry.decisionNumber,
    document: DOCUMENT,
    prompt: entry.prompt,
  });

  server.use(
    http.get(apiPath("/api/v1/review/mappings"), ({ request }) => {
      const params = new URL(request.url).searchParams;
      state.listRequests.push(params);
      const wanted = (params.get("state") ?? "unverified") as State;
      const field = params.get("field");
      const all = [...state.entries.values()].filter(
        (entry) =>
          entry.mapping.verification_state === wanted &&
          (field === null || entry.mapping.field === field),
      );
      const ordered =
        wanted === "unverified"
          ? all
              .map((entry, index) => ({ entry, index }))
              .sort(
                (a, b) =>
                  PRIORITY[a.entry.mapping.method] - PRIORITY[b.entry.mapping.method] ||
                  a.index - b.index,
              )
              .map(({ entry }) => entry)
          : all;
      const offset = Number(params.get("cursor") ?? 0);
      const size = Number(params.get("limit") ?? pageSize);
      const items = ordered.slice(offset, offset + size);
      const next = offset + items.length;
      return HttpResponse.json(page(items.map(item), next < ordered.length ? String(next) : null));
    }),
    http.get(apiPath("/api/v1/review/mappings/:id"), ({ params }) => {
      const entry = state.entries.get(String(params.id));
      return entry
        ? HttpResponse.json({ ...item(entry), fact: entry.fact })
        : HttpResponse.json(problem(404, "mapping_not_found"), { status: 404 });
    }),
    http.get(apiPath("/api/v1/mappings/:id/history"), ({ params }) => {
      const entry = state.entries.get(String(params.id));
      return entry
        ? HttpResponse.json({ decisions: entry.decisions })
        : HttpResponse.json(problem(404, "mapping_not_found"), { status: 404 });
    }),
    http.post(apiPath("/api/v1/mappings/:id/decisions"), async ({ params, request }) => {
      const id = String(params.id);
      const body = (await request.json()) as Schemas["MappingDecisionRequest"];
      state.requests.push({ mappingId: id, body });
      const entry = state.entries.get(id);
      if (!entry) return HttpResponse.json(problem(404, "mapping_not_found"), { status: 404 });
      if (state.refuseNext) {
        const refusal = state.refuseNext;
        state.refuseNext = undefined;
        return HttpResponse.json(problem(refusal.status, refusal.code), { status: refusal.status });
      }
      if (body.expected_decision_number !== entry.decisionNumber) {
        return HttpResponse.json(problem(409, "decision_conflict"), { status: 409 });
      }
      const to = TRANSITIONS[body.decision]?.[entry.mapping.verification_state];
      if (!to) return HttpResponse.json(problem(409, "invalid_transition"), { status: 409 });
      if (body.decision === "reject" && !body.reason?.trim()) {
        return HttpResponse.json(problem(422, "decision_reason_required"), { status: 422 });
      }
      const number = (entry.decisionNumber ?? 0) + 1;
      const decision: Decision = {
        id: `dec-${id}-${number}`,
        mapping_id: id,
        decision_number: number,
        decision: body.decision,
        from_state: entry.mapping.verification_state,
        to_state: to,
        reviewer_id: "u-1",
        reviewer_label: "Local user",
        reason: body.reason ?? null,
        decided_at: "2026-10-20T10:00:00Z",
      };
      entry.mapping = { ...entry.mapping, verification_state: to };
      entry.decisionNumber = number;
      entry.decisions.push(decision);
      return HttpResponse.json({ decision, mapping: entry.mapping }, { status: 201 });
    }),
  );
  return state;
}
