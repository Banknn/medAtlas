import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { HttpResponse, http } from "msw";
import { createMemoryRouter, RouterProvider } from "react-router";
import { createQueryClient } from "@/core/query/queryClient";
import {
  apiPath,
  document,
  extractionRun,
  fact,
  page,
  processingRun,
  segment,
  version,
} from "@/core/test/fixtures";
import { server } from "@/core/test/server";
import { routes } from "./routes";

const BASE = apiPath("/api/v1/documents/d-1/versions/v-1");

function serve({ parsed }: { parsed: boolean }) {
  server.use(
    http.get(BASE, () => HttpResponse.json(version())),
    http.get(apiPath("/api/v1/documents/d-1"), () =>
      HttpResponse.json(document({ subject_state: "assigned", subject_id: "s-1" })),
    ),
    http.get(apiPath("/api/v1/processing-runs"), ({ request }) => {
      const stage = new URL(request.url).searchParams.get("stage");
      if (stage === "extract") return HttpResponse.json(page(parsed ? [extractionRun()] : []));
      return HttpResponse.json(page(parsed ? [processingRun()] : []));
    }),
    http.get(`${BASE}/segments`, () =>
      HttpResponse.json({
        parse_run: processingRun(),
        items: [segment({ text: "The patient has type 2 diabetes mellitus and no chest pain." })],
        next_cursor: null,
      }),
    ),
    http.get(`${BASE}/facts`, () => HttpResponse.json(page([fact()]))),
  );
}

function renderPage() {
  const router = createMemoryRouter(routes, {
    initialEntries: ["/documents/d-1/versions/v-1"],
  });
  return render(
    <QueryClientProvider client={createQueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

describe("the version page", () => {
  it("shows parsing, extraction, the conditions found, and the text, in that order", async () => {
    serve({ parsed: true });
    renderPage();

    expect(await screen.findByRole("region", { name: "Parsing" })).toBeInTheDocument();
    expect(await screen.findByRole("region", { name: "Extraction" })).toBeInTheDocument();
    const found = await screen.findByRole("region", { name: "Conditions found" });
    expect(await within(found).findByText("AI-extracted")).toBeInTheDocument();
    expect(await screen.findByRole("region", { name: "Text" })).toBeInTheDocument();

    const order = screen
      .getAllByRole("heading", { level: 2 })
      .map((heading) => heading.textContent)
      .filter((name) => ["Parsing", "Extraction", "Conditions found", "Text"].includes(name ?? ""));
    expect(order).toEqual(["Parsing", "Extraction", "Conditions found", "Text"]);
  });

  it("tells an unparsed version to be parsed first, and does not offer extraction", async () => {
    serve({ parsed: false });
    renderPage();
    expect(
      await screen.findByText("Parse this version first. Extraction reads the parsed text."),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Extract conditions" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Parse this version" })).toBeEnabled();
  });
});
