import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { apiPath, problem, syntheticBatch } from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { GenerateBatchForm } from "./GenerateBatchForm";

const ENDPOINT = apiPath("/api/v1/synthetic/batches");

/** Records every request, so tests can tell whether (and what) the form sent. */
function captureCreates(
  response: () => Response = () => HttpResponse.json(syntheticBatch(), { status: 201 }),
) {
  const bodies: unknown[] = [];
  server.use(
    http.post(ENDPOINT, async ({ request }) => {
      bodies.push(await request.json());
      return response();
    }),
  );
  return bodies;
}

async function enter(label: string, value: string) {
  const input = screen.getByLabelText(label);
  await userEvent.clear(input);
  if (value) await userEvent.type(input, value);
}

describe("GenerateBatchForm", () => {
  it("is accessible, states what it makes, and offers a purpose without a default of clinical use", async () => {
    const { container } = renderWithProviders(<GenerateBatchForm />);
    expect(
      screen.getByRole("heading", { name: "Generate a batch of synthetic subjects and documents" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/same seed and settings always make the same data/),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("radio", { name: /Evaluation: kept out of the usual lists/ }),
    ).toBeChecked();
    expect(
      screen.getByRole("radio", { name: /Research: shown beside your own subjects/ }),
    ).not.toBeChecked();
    await expectNoAxeViolations(container);
  });

  it("sends the settings as chosen", async () => {
    const bodies = captureCreates();
    renderWithProviders(<GenerateBatchForm />);
    await enter("Seed", "42");
    await enter("Subjects", "5");
    await enter("Documents per subject", "2");
    await userEvent.selectOptions(screen.getByLabelText("Noise level"), "3");
    await userEvent.click(screen.getByRole("radio", { name: /Research/ }));
    await userEvent.click(screen.getByRole("button", { name: "Generate" }));

    expect(await screen.findByText(/Made batch/)).toBeInTheDocument();
    expect(bodies).toEqual([
      { seed: 42, subjects: 5, documents_per_subject: 2, noise_level: 3, purpose: "research" },
    ]);
  });

  it("tells the person what was made", async () => {
    captureCreates();
    renderWithProviders(<GenerateBatchForm />);
    await userEvent.click(screen.getByRole("button", { name: "Generate" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Made batch generated-template-v1-seed1-3x4-noise1-evaluation: 3 subjects and 12 documents.",
    );
  });

  it("says when the batch already existed in full and nothing changed", async () => {
    captureCreates(() => HttpResponse.json(syntheticBatch(), { status: 200 }));
    renderWithProviders(<GenerateBatchForm />);
    await userEvent.click(screen.getByRole("button", { name: "Generate" }));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "already exists in full, so nothing changed",
    );
  });

  it.each([
    ["Subjects", "0", "Enter a whole number from 1 to 25."],
    ["Subjects", "26", "Enter a whole number from 1 to 25."],
    ["Subjects", "two", "Enter a whole number from 1 to 25."],
    ["Documents per subject", "9", "Enter a whole number from 1 to 8."],
    ["Seed", "-1", "Enter a seed: a whole number from 0 up."],
    ["Seed", "", "Enter a seed: a whole number from 0 up."],
  ])("sends nothing when %s is %j", async (label, value, message) => {
    const bodies = captureCreates();
    renderWithProviders(<GenerateBatchForm />);
    await enter(label, value);
    await userEvent.click(screen.getByRole("button", { name: "Generate" }));

    expect(screen.getByLabelText(label)).toHaveAccessibleDescription(
      expect.stringContaining(message),
    );
    expect(screen.getByLabelText(label)).toBeInvalid();
    expect(bodies).toEqual([]);
  });

  it("shows the server's refusal in the person's language", async () => {
    captureCreates(() => HttpResponse.json(problem(409, "dataset_changed"), { status: 409 }));
    renderWithProviders(<GenerateBatchForm />);
    await userEvent.click(screen.getByRole("button", { name: "Generate" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The generator no longer makes the set this batch was made from",
    );
  });

  it("cannot be pressed again while a request is in flight", async () => {
    server.use(http.post(ENDPOINT, () => new Promise(() => undefined)));
    renderWithProviders(<GenerateBatchForm />);
    await userEvent.click(screen.getByRole("button", { name: "Generate" }));
    expect(await screen.findByRole("button", { name: "Generating…" })).toBeDisabled();
  });
});
