import { HttpResponse, http } from "msw";
import type { components } from "@/core/api/schema";
import { apiPath, page, problem } from "./fixtures";
import { server } from "./server";

type Schemas = components["schemas"];
type Fact =
  | Schemas["ConditionFactResponse"]
  | Schemas["ObservationFactResponse"]
  | Schemas["MedicationStatementFactResponse"];
type State = Fact["verification_state"];
type Decision = Schemas["DecisionResponse"];
type Revision = Schemas["RevisionResponse"];
type Reason = Schemas["ReviewItemResponse"]["reasons"][number];
type Correction = NonNullable<Schemas["DecisionRequest"]["correction"]>;

export interface FakeEntry {
  fact: Fact;
  /**
   * The number of the fact's latest decision, or null if nobody has decided it. Like the real API
   * it is served on the review item and nowhere on the fact (ADR-0018, D1).
   */
  decisionNumber: number | null;
  reasons: Reason[];
  decisions: Decision[];
  /** Revision 1 is the extraction's; the fake adds a reviewer's on every correction. */
  revisions: Revision[];
}

export interface FakeReview {
  entries: Map<string, FakeEntry>;
  /** Every decision request the fake received, as sent. */
  requests: { factId: string; body: Schemas["DecisionRequest"] }[];
  listRequests: URLSearchParams[];
  pageSize: number;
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

/** What the real API gives with every item: the producing run's prompt, by name and version only. */
export const PROMPT = { name: "extract_facts", version: 1 };

const TRANSITIONS: Record<string, Partial<Record<State, State>>> = {
  verify: { unverified: "verified" },
  correct: { unverified: "corrected" },
  reject: { unverified: "rejected" },
  reopen: { verified: "unverified", corrected: "unverified", rejected: "unverified" },
};

const contentOf = (fact: Fact): Revision["content"] => {
  const attributes = {
    polarity: fact.polarity,
    experiencer: fact.experiencer,
    modality: fact.modality,
    certainty: fact.certainty,
  };
  if (fact.fact_type === "condition") {
    return { fact_type: "condition", condition_text: fact.condition_text, ...attributes };
  }
  if (fact.fact_type === "observation") {
    return {
      fact_type: "observation",
      name: fact.name,
      value_text: fact.value_text,
      unit: fact.unit,
      reference_range: fact.reference_range,
      flag: fact.flag,
      ...attributes,
    };
  }
  return {
    fact_type: "medication_statement",
    substance: fact.substance,
    dose: fact.dose,
    route: fact.route,
    frequency: fact.frequency,
    status: fact.status,
    status_text: fact.status_text,
    ...attributes,
  };
};

/** A fact with a correction applied: the same fact, a new revision, the reviewer's words. */
function corrected(fact: Fact, correction: Correction, revision: number): Fact {
  const { fact_type: _kind, ...changes } = correction;
  const next = { ...fact, ...changes, revision_number: revision };
  if (next.fact_type === "observation") {
    const value = next.value_text;
    next.value_numeric = /^[+-]?[0-9]+([.][0-9]+)?$/.test(value) ? value : null;
  }
  return next as Fact;
}

/**
 * A fake of the review endpoints that behaves like the real ones: the same state machine, the same
 * conflict rule (`expected_decision_number`), the same reason rule, and a correction that makes a
 * new revision beside the original. Tests read what was sent from `requests`.
 */
export function serveReview(
  /** A fact already decided says so with `decisionNumber`; one nobody has decided has none. */
  initial: { fact: Fact; reasons?: Reason[]; decisionNumber?: number }[],
  options: { pageSize?: number } = {},
): FakeReview {
  const state: FakeReview = {
    entries: new Map(),
    requests: [],
    listRequests: [],
    pageSize: options.pageSize ?? 25,
    refuseNext: undefined,
  };
  for (const { fact, reasons, decisionNumber } of initial) {
    state.entries.set(fact.id, {
      fact,
      decisionNumber: decisionNumber ?? null,
      reasons: reasons ?? [],
      decisions: [],
      revisions: [
        {
          revision_number: 1,
          created_at: fact.created_at,
          written_by: "extraction",
          run_id: fact.producer.run_id,
          reviewer_id: null,
          content: contentOf(fact),
        },
      ],
    });
  }
  const item = (entry: FakeEntry) => ({
    fact: entry.fact,
    decision_number: entry.decisionNumber,
    document: DOCUMENT,
    prompt: PROMPT,
    reasons: entry.reasons,
  });

  server.use(
    http.get(apiPath("/api/v1/review/facts"), ({ request }) => {
      const params = new URL(request.url).searchParams;
      state.listRequests.push(params);
      const wanted = (params.get("state") ?? "unverified") as State;
      const kind = params.get("fact_type");
      const all = [...state.entries.values()].filter(
        (entry) =>
          entry.fact.verification_state === wanted &&
          (kind === null || entry.fact.fact_type === kind),
      );
      // The queue puts facts with a reason first, then the rest, each in the order they came.
      const ordered =
        wanted === "unverified"
          ? [
              ...all.filter((e) => e.reasons.length > 0),
              ...all.filter((e) => e.reasons.length === 0),
            ]
          : all;
      const offset = Number(params.get("cursor") ?? 0);
      const size = Number(params.get("limit") ?? state.pageSize);
      const items = ordered.slice(offset, offset + size);
      const next = offset + items.length;
      return HttpResponse.json(page(items.map(item), next < ordered.length ? String(next) : null));
    }),
    http.get(apiPath("/api/v1/review/facts/:id"), ({ params }) => {
      const entry = state.entries.get(String(params.id));
      return entry
        ? HttpResponse.json(item(entry))
        : HttpResponse.json(problem(404, "fact_not_found"), { status: 404 });
    }),
    http.get(apiPath("/api/v1/facts/:id/history"), ({ params }) => {
      const entry = state.entries.get(String(params.id));
      return entry
        ? HttpResponse.json({ decisions: entry.decisions, revisions: entry.revisions })
        : HttpResponse.json(problem(404, "fact_not_found"), { status: 404 });
    }),
    http.post(apiPath("/api/v1/facts/:id/decisions"), async ({ params, request }) => {
      const id = String(params.id);
      const body = (await request.json()) as Schemas["DecisionRequest"];
      state.requests.push({ factId: id, body });
      const entry = state.entries.get(id);
      if (!entry) return HttpResponse.json(problem(404, "fact_not_found"), { status: 404 });
      if (state.refuseNext) {
        const refusal = state.refuseNext;
        state.refuseNext = undefined;
        return HttpResponse.json(problem(refusal.status, refusal.code), { status: refusal.status });
      }
      if (body.expected_decision_number !== entry.decisionNumber) {
        return HttpResponse.json(problem(409, "decision_conflict"), { status: 409 });
      }
      const to = TRANSITIONS[body.decision]?.[entry.fact.verification_state];
      if (!to) return HttpResponse.json(problem(409, "invalid_transition"), { status: 409 });
      if ((body.decision === "reject" || body.decision === "correct") && !body.reason?.trim()) {
        return HttpResponse.json(problem(422, "decision_reason_required"), { status: 422 });
      }
      let fact = entry.fact;
      if (body.decision === "correct" && body.correction) {
        const revision = entry.revisions.length + 1;
        fact = corrected(fact, body.correction, revision);
        entry.revisions.push({
          revision_number: revision,
          created_at: "2026-10-16T10:00:00Z",
          written_by: "reviewer",
          run_id: null,
          reviewer_id: "u-1",
          content: contentOf(fact),
        });
      }
      const number = (entry.decisionNumber ?? 0) + 1;
      const decision: Decision = {
        id: `dec-${id}-${number}`,
        fact_id: id,
        decision_number: number,
        decision: body.decision,
        from_state: entry.fact.verification_state,
        to_state: to,
        revision_number: fact.revision_number,
        reviewer_id: "u-1",
        reviewer_label: "Local user",
        reason: body.reason ?? null,
        decided_at: "2026-10-16T10:00:00Z",
      };
      entry.fact = { ...fact, verification_state: to };
      entry.decisionNumber = number;
      entry.decisions.push(decision);
      return HttpResponse.json({ decision, fact: entry.fact }, { status: 201 });
    }),
  );
  return state;
}
