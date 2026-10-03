import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { apiPath, problem, subject } from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { CreateSubjectForm } from "./CreateSubjectForm";

const ENDPOINT = apiPath("/api/v1/subjects");

/** Records every create request, so tests can tell whether (and what) the form sent. */
function captureCreates(
  response: () => Response = () => HttpResponse.json(subject(), { status: 201 }),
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

describe("CreateSubjectForm", () => {
  it("is accessible and offers no way to create anything but a synthetic subject", async () => {
    const { container } = renderWithProviders(<CreateSubjectForm />);
    expect(screen.getByRole("heading", { name: "Create a synthetic subject" })).toBeInTheDocument();
    expect(screen.getByText(/Never a real name/)).toBeInTheDocument();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument(); // no "synthetic" switch to flip
    await expectNoAxeViolations(container);
  });

  it("needs a label and sends nothing without one", async () => {
    const bodies = captureCreates();
    renderWithProviders(<CreateSubjectForm />);
    await userEvent.click(screen.getByRole("button", { name: "Create subject" }));

    const label = screen.getByLabelText("Label");
    expect(screen.getByText("Enter a label for the subject.")).toBeInTheDocument();
    expect(label).toBeInvalid();
    expect(bodies).toEqual([]);
  });

  it("needs a birth date value once a precision is chosen", async () => {
    const bodies = captureCreates();
    renderWithProviders(<CreateSubjectForm />);
    await userEvent.type(screen.getByLabelText("Label"), "SYN-0042");
    await userEvent.selectOptions(screen.getByLabelText("Precision"), "year");
    await userEvent.click(screen.getByRole("button", { name: "Create subject" }));

    expect(screen.getByText(/Enter the birth date/)).toBeInTheDocument();
    expect(bodies).toEqual([]);
  });

  it("creates a subject with demographics at the precision entered, then clears the form", async () => {
    const bodies = captureCreates(() =>
      HttpResponse.json(subject({ display_label: "SYN-0042" }), { status: 201 }),
    );
    renderWithProviders(<CreateSubjectForm />);

    await userEvent.type(screen.getByLabelText("Label"), "  SYN-0042  ");
    await userEvent.selectOptions(screen.getByLabelText("Recorded sex"), "female");
    await userEvent.selectOptions(screen.getByLabelText("Precision"), "year");
    await userEvent.type(screen.getByLabelText("Birth date"), "1984");
    await userEvent.click(screen.getByRole("button", { name: "Create subject" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Created subject SYN-0042.");
    expect(bodies).toEqual([
      {
        display_label: "SYN-0042",
        recorded_sex: "female",
        birth_date: { value: "1984", precision: "year" },
      },
    ]);
    expect(screen.getByLabelText("Label")).toHaveValue("");
    expect(screen.queryByLabelText("Birth date")).not.toBeInTheDocument();
  });

  it("sends only what was entered", async () => {
    const bodies = captureCreates();
    renderWithProviders(<CreateSubjectForm />);
    await userEvent.type(screen.getByLabelText("Label"), "SYN-0043");
    await userEvent.click(screen.getByRole("button", { name: "Create subject" }));
    await screen.findByRole("status");
    expect(bodies).toEqual([{ display_label: "SYN-0043" }]);
  });

  it("explains a refusal in the app's own words, not the server's", async () => {
    captureCreates(() => HttpResponse.json(problem(422, "invalid_birth_date"), { status: 422 }));
    renderWithProviders(<CreateSubjectForm />);
    await userEvent.type(screen.getByLabelText("Label"), "SYN-0044");
    await userEvent.click(screen.getByRole("button", { name: "Create subject" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("The birth date is not valid.");
    expect(alert).not.toHaveTextContent("Server wording");
  });

  it("says when the server cannot be reached", async () => {
    server.use(http.post(ENDPOINT, () => HttpResponse.error()));
    renderWithProviders(<CreateSubjectForm />);
    await userEvent.type(screen.getByLabelText("Label"), "SYN-0045");
    await userEvent.click(screen.getByRole("button", { name: "Create subject" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("could not be reached");
  });
});
