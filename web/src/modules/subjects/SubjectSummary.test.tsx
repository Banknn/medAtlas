import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { apiPath, problem, subject } from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { SubjectSummary } from "./SubjectSummary";

const ENDPOINT = apiPath("/api/v1/subjects/s-1");

describe("SubjectSummary", () => {
  it("shows recorded demographics as recorded, to the precision they were recorded", async () => {
    server.use(
      http.get(ENDPOINT, () =>
        HttpResponse.json(
          subject({
            recorded_sex: "male",
            birth_date: { value: "1971-06", precision: "month" },
          }),
        ),
      ),
    );
    const { container } = renderWithProviders(<SubjectSummary subjectId="s-1" />);

    expect(await screen.findByText("Synthetic subject")).toBeInTheDocument();
    expect(screen.getByText("Male")).toBeInTheDocument();
    expect(screen.getByText(/June 1971/)).toBeInTheDocument(); // a month, never a fake day
    expect(screen.getByText(/not clinical facts/)).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("says when nothing was recorded instead of leaving a blank", async () => {
    server.use(http.get(ENDPOINT, () => HttpResponse.json(subject())));
    renderWithProviders(<SubjectSummary subjectId="s-1" />);
    expect(await screen.findAllByText("Not recorded")).toHaveLength(2);
  });

  it("explains an unknown subject", async () => {
    server.use(
      http.get(ENDPOINT, () =>
        HttpResponse.json(problem(404, "subject_not_found"), { status: 404 }),
      ),
    );
    renderWithProviders(<SubjectSummary subjectId="s-1" />);
    expect(await screen.findByRole("heading", { name: "Subject not found" })).toBeInTheDocument();
  });

  it("shows an error with retry for any other failure", async () => {
    server.use(http.get(ENDPOINT, () => new HttpResponse(null, { status: 500 })));
    renderWithProviders(<SubjectSummary subjectId="s-1" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Subjects could not be loaded");

    server.use(http.get(ENDPOINT, () => HttpResponse.json(subject())));
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Synthetic subject")).toBeInTheDocument();
  });
});
