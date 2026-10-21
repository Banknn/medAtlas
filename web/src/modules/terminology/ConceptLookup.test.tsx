import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import {
  apiPath,
  concept,
  conceptEntry,
  page,
  problem,
  terminologySystem,
} from "@/core/test/fixtures";
import { nth } from "@/core/test/nth";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { ConceptLookup } from "./ConceptLookup";

type Entry = ReturnType<typeof conceptEntry>;
type System = ReturnType<typeof terminologySystem>;

const UCUM = terminologySystem({
  id: "sys-2",
  code: "ucum",
  version: "2.2-s1",
  name: "Unified Code for Units of Measure (UCUM), a subset of common units",
  kind: "external_subset",
  license_note: "The codes are UCUM codes, maintained by someone else; check the licence.",
  concept_count: 1,
});

const DIABETES = conceptEntry();
const HYPERTENSION = conceptEntry({
  concept: concept({ id: "c-4", code: "COND-HYPERTENSION", display: "Hypertension" }),
  synonyms: ["HTN", "high blood pressure"],
});
const UNIT = conceptEntry({
  concept: concept({
    id: "c-3",
    code: "mg/dL",
    display: "milligram per decilitre",
    domain: "unit",
    system: { code: "ucum", version: "2.2-s1", name: UCUM.name, kind: "external_subset" },
  }),
  synonyms: [],
});

interface Fake {
  systems: System[];
  concepts: Entry[];
  pageSize: number;
  conceptRequests: URLSearchParams[];
}

/** A fake of the two endpoints, filtering like the real ones (text in name, code, or a synonym). */
function serve(initial: Partial<Fake> = {}): Fake {
  const state: Fake = {
    systems: [terminologySystem(), UCUM],
    concepts: [DIABETES, HYPERTENSION, UNIT],
    pageSize: 50,
    conceptRequests: [],
    ...initial,
  };
  server.use(
    http.get(apiPath("/api/v1/terminology/systems"), () =>
      HttpResponse.json({ items: state.systems }),
    ),
    http.get(apiPath("/api/v1/terminology/concepts"), ({ request }) => {
      const params = new URL(request.url).searchParams;
      state.conceptRequests.push(params);
      const text = (params.get("q") ?? "").toLowerCase();
      const matching = state.concepts.filter(
        (entry) =>
          (params.get("domain") === null || entry.concept.domain === params.get("domain")) &&
          (params.get("system") === null || entry.concept.system.code === params.get("system")) &&
          (text === "" ||
            [entry.concept.display, entry.concept.code, ...entry.synonyms].some((word) =>
              word.toLowerCase().includes(text),
            )),
      );
      const offset = Number(params.get("cursor") ?? 0);
      const items = matching.slice(offset, offset + state.pageSize);
      const next = offset + items.length;
      return HttpResponse.json(page(items, next < matching.length ? String(next) : null));
    }),
  );
  return state;
}

describe("ConceptLookup", () => {
  it("says what is loaded, what kind of system each is, and under what licence", async () => {
    serve();
    const { container } = renderWithProviders(<ConceptLookup />);

    const systems = await screen.findByRole("region", { name: "Loaded systems" });
    expect(await within(systems).findByText("medatlas-sample version 1")).toBeInTheDocument();
    expect(within(systems).getByText("Local sample, not a standard")).toBeInTheDocument();
    expect(within(systems).getByText("47 concepts")).toBeInTheDocument();
    expect(within(systems).getByText(/Licence: Invented for MedAtlas/)).toBeInTheDocument();
    expect(within(systems).getByText("ucum version 2.2-s1")).toBeInTheDocument();
    expect(within(systems).getByText("Subset of an external standard")).toBeInTheDocument();
    expect(within(systems).getByText("1 concept")).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("lists the concepts with their system and their synonyms, and says how many are shown", async () => {
    serve();
    renderWithProviders(<ConceptLookup />);
    const list = await screen.findByRole("list", { name: "Concepts" });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(3);
    expect(within(nth(items, 0)).getByText("Type 2 diabetes mellitus")).toBeInTheDocument();
    expect(within(nth(items, 0)).getByText("COND-T2DM")).toBeInTheDocument();
    expect(
      within(nth(items, 0)).getByText(/Also written: T2DM · type 2 diabetes/),
    ).toBeInTheDocument();
    expect(within(nth(items, 2)).getByText("Unit")).toBeInTheDocument();
    expect(screen.getByText("3 shown")).toBeInTheDocument();
  });

  it("searches by a name, a synonym, or a code, asking the server, and says when nothing matches", async () => {
    const fake = serve();
    renderWithProviders(<ConceptLookup />);
    const user = userEvent.setup();
    await screen.findByRole("list", { name: "Concepts" });

    await user.type(
      screen.getByRole("searchbox", { name: "Search by name, synonym, or code" }),
      "htn",
    );
    await waitFor(() => expect(fake.conceptRequests.at(-1)?.get("q")).toBe("htn"));
    const list = await screen.findByRole("list", { name: "Concepts" });
    await waitFor(() => expect(within(list).getAllByRole("listitem")).toHaveLength(1));
    expect(within(list).getByText("COND-HYPERTENSION")).toBeInTheDocument();

    await user.clear(screen.getByRole("searchbox"));
    await user.type(screen.getByRole("searchbox"), "nothing like this");
    expect(await screen.findByText("No concept matches")).toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Concepts" })).toBeNull();
  });

  it("limits the search to a kind or a system", async () => {
    const fake = serve();
    renderWithProviders(<ConceptLookup />);
    const user = userEvent.setup();
    await screen.findByRole("list", { name: "Concepts" });

    await user.selectOptions(screen.getByRole("combobox", { name: "Kind" }), "unit");
    await waitFor(() => expect(fake.conceptRequests.at(-1)?.get("domain")).toBe("unit"));
    await waitFor(() =>
      expect(
        within(screen.getByRole("list", { name: "Concepts" })).getAllByRole("listitem"),
      ).toHaveLength(1),
    );

    await user.selectOptions(screen.getByRole("combobox", { name: "Kind" }), "");
    await user.selectOptions(screen.getByRole("combobox", { name: "System" }), "medatlas-sample");
    await waitFor(() => expect(fake.conceptRequests.at(-1)?.get("system")).toBe("medatlas-sample"));
    await waitFor(() =>
      expect(
        within(screen.getByRole("list", { name: "Concepts" })).getAllByRole("listitem"),
      ).toHaveLength(2),
    );
  });

  it("loads more when there is another page", async () => {
    serve({ pageSize: 2 });
    renderWithProviders(<ConceptLookup />);
    const user = userEvent.setup();
    const list = await screen.findByRole("list", { name: "Concepts" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
    await user.click(screen.getByRole("button", { name: "Load more" }));
    await waitFor(() =>
      expect(
        within(screen.getByRole("list", { name: "Concepts" })).getAllByRole("listitem"),
      ).toHaveLength(3),
    );
    expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
  });

  it("says nothing is loaded, and how to load it, rather than showing an empty page", async () => {
    serve({ systems: [], concepts: [] });
    const { container } = renderWithProviders(<ConceptLookup />);
    expect(await screen.findByText("No terminology is loaded")).toBeInTheDocument();
    expect(screen.getByText(/make terminology/)).toBeInTheDocument();
    expect(await screen.findByText("No concepts")).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("shows an error with a way to retry for each part that cannot be read", async () => {
    server.use(
      http.get(apiPath("/api/v1/terminology/systems"), () =>
        HttpResponse.json(problem(500, "internal_error"), { status: 500 }),
      ),
      http.get(apiPath("/api/v1/terminology/concepts"), () =>
        HttpResponse.json(problem(500, "internal_error"), { status: 500 }),
      ),
    );
    renderWithProviders(<ConceptLookup />);
    expect(
      await screen.findByText("The systems could not be loaded. Try again."),
    ).toBeInTheDocument();
    expect(
      await screen.findByText("The concepts could not be loaded. Try again."),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Try again" })).toHaveLength(2);
  });

  it("is available in Thai", async () => {
    serve();
    await setLanguage("th");
    renderWithProviders(<ConceptLookup />);
    expect(await screen.findByText("ระบบรหัสที่โหลดไว้")).toBeInTheDocument();
    expect((await screen.findAllByText("ชุดตัวอย่างในเครื่อง ไม่ใช่มาตรฐาน")).length).toBeGreaterThan(0);
    expect(await screen.findByText("47 แนวคิด")).toBeInTheDocument();
  });
});
