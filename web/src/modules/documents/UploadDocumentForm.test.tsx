import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { afterEach, vi } from "vitest";
import { ApiError } from "@/core/api/errors";
import { ProblemError } from "@/core/api/problem";
import { uploadForm } from "@/core/api/upload";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { apiPath, document, page, problem, subject, version } from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { UploadDocumentForm } from "./UploadDocumentForm";

// The XHR transport is covered by its own tests; here only the form's behaviour is under test.
vi.mock("@/core/api/upload", () => ({ uploadForm: vi.fn() }));
const mockedUpload = vi.mocked(uploadForm);

const note = () => new File(["SYNTHETIC. Note."], "note.txt", { type: "text/plain" });

function serveSubjects(...subjects: ReturnType<typeof subject>[]) {
  server.use(http.get(apiPath("/api/v1/subjects"), () => HttpResponse.json(page(subjects))));
}

function lastForm(): FormData {
  const call = mockedUpload.mock.calls.at(-1);
  if (!call) throw new Error("nothing was uploaded");
  return call[1];
}

afterEach(() => mockedUpload.mockReset());

describe("UploadDocumentForm", () => {
  it("reminds the person to upload synthetic documents only, and is accessible", async () => {
    serveSubjects();
    const { container } = renderWithProviders(<UploadDocumentForm />);
    expect(screen.getByText(/must never receive real patient data/)).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("needs a file and uploads nothing without one", async () => {
    serveSubjects();
    renderWithProviders(<UploadDocumentForm />);
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(screen.getByText("Choose a file to upload.")).toBeInTheDocument();
    expect(screen.getByLabelText("File")).toBeInvalid();
    expect(mockedUpload).not.toHaveBeenCalled();
  });

  it("uploads the file with its type, description, and chosen subject", async () => {
    serveSubjects(subject({ id: "s-1", display_label: "SYN-0001" }));
    mockedUpload.mockResolvedValue({
      status: 201,
      data: document({ id: "d-9", latest_version: version({ original_filename: "note.txt" }) }),
    });
    renderWithProviders(<UploadDocumentForm />);
    await screen.findByRole("option", { name: "SYN-0001" });

    await userEvent.upload(screen.getByLabelText("File"), note());
    await userEvent.selectOptions(screen.getByLabelText("Document type"), "note");
    await userEvent.type(screen.getByLabelText("Description (optional)"), "  Synthetic note  ");
    await userEvent.selectOptions(screen.getByLabelText("Subject (optional)"), "SYN-0001");
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));

    const status = await screen.findByRole("status");
    expect(status).toHaveTextContent("Uploaded note.txt.");
    expect(screen.getByRole("link", { name: "Open document" })).toHaveAttribute(
      "href",
      "/documents/d-9",
    );

    expect(mockedUpload.mock.calls[0]?.[0]).toBe("http://api.test/api/v1/documents");
    const form = lastForm();
    expect((form.get("file") as File).name).toBe("note.txt");
    expect(form.get("document_type")).toBe("note");
    expect(form.get("source_description")).toBe("Synthetic note");
    expect(form.get("subject_id")).toBe("s-1");
  });

  it("leaves the subject out when none is chosen, so the document stays unassigned", async () => {
    serveSubjects(subject());
    mockedUpload.mockResolvedValue({ status: 201, data: document() });
    renderWithProviders(<UploadDocumentForm />);
    await userEvent.upload(screen.getByLabelText("File"), note());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
    const form = lastForm();
    expect(form.has("subject_id")).toBe(false);
    expect(form.has("source_description")).toBe(false);
    expect(form.get("document_type")).toBe("other");
  });

  it("uses the subject it was given and shows no picker", async () => {
    mockedUpload.mockResolvedValue({ status: 201, data: document() });
    renderWithProviders(<UploadDocumentForm subjectId="s-7" />);
    expect(screen.queryByLabelText("Subject (optional)")).not.toBeInTheDocument();
    await userEvent.upload(screen.getByLabelText("File"), note());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");
    expect(lastForm().get("subject_id")).toBe("s-7");
  });

  it("shows upload progress while sending, and disables the button", async () => {
    serveSubjects();
    mockedUpload.mockImplementation((_url, _form, options) => {
      options?.onProgress?.(0.5);
      return new Promise(() => undefined); // still uploading
    });
    renderWithProviders(<UploadDocumentForm />);
    await userEvent.upload(screen.getByLabelText("File"), note());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));

    const bar = await screen.findByRole("progressbar", { name: "Upload progress" });
    await waitFor(() => expect(bar).toHaveAttribute("value", "50"));
    expect(screen.getByText("50%")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Uploading…" })).toBeDisabled();
  });

  it("clears the file after a successful upload so the same file is not sent twice", async () => {
    serveSubjects();
    mockedUpload.mockResolvedValue({ status: 201, data: document() });
    renderWithProviders(<UploadDocumentForm />);
    await userEvent.upload(screen.getByLabelText("File"), note());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    await screen.findByRole("status");

    expect((screen.getByLabelText("File") as HTMLInputElement).files).toHaveLength(0);
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(screen.getByText("Choose a file to upload.")).toBeInTheDocument();
    expect(mockedUpload).toHaveBeenCalledTimes(1);
  });

  it.each([
    [
      "unsupported_media_type",
      415,
      "Only UTF-8 text (.txt) and Markdown (.md) files are accepted.",
    ],
    ["file_too_large", 413, "The file is larger than the allowed size."],
    ["empty_file", 422, "The file is empty."],
    ["subject_not_found", 422, "That subject no longer exists."],
  ])("explains a %s refusal in the app's own words", async (code, status, message) => {
    serveSubjects();
    mockedUpload.mockRejectedValue(new ProblemError(problem(status, code)));
    renderWithProviders(<UploadDocumentForm />);
    await userEvent.upload(screen.getByLabelText("File"), note());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(message);
    expect(alert).not.toHaveTextContent("Server wording");
  });

  it("says when the server cannot be reached, and lets the person try again", async () => {
    serveSubjects();
    mockedUpload.mockRejectedValueOnce(new ApiError(0));
    renderWithProviders(<UploadDocumentForm />);
    await userEvent.upload(screen.getByLabelText("File"), note());
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("could not be reached");

    mockedUpload.mockResolvedValueOnce({ status: 201, data: document() });
    await userEvent.click(screen.getByRole("button", { name: "Upload" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Uploaded");
  });

  describe("the document date", () => {
    it("is optional, labelled as recorded by the person, and not sent when left out", async () => {
      serveSubjects();
      mockedUpload.mockResolvedValue({ status: 201, data: document() });
      renderWithProviders(<UploadDocumentForm />);
      const fieldset = screen.getByRole("group", { name: "Document date (optional)" });
      expect(fieldset).toHaveTextContent("Nothing checks it.");
      expect(fieldset).toHaveTextContent("only date MedAtlas uses");
      expect(screen.getByLabelText("Precision")).toHaveValue("");
      expect(screen.queryByLabelText("Document date")).not.toBeInTheDocument();

      await userEvent.upload(screen.getByLabelText("File"), note());
      await userEvent.click(screen.getByRole("button", { name: "Upload" }));
      await screen.findByRole("status");
      const form = lastForm();
      expect(form.has("document_date")).toBe(false);
      expect(form.has("document_date_precision")).toBe(false);
    });

    it.each([
      ["year", "2024", "2024"],
      ["month", "2024-03", "2024-03"],
      ["day", "2024-03-04", "2024-03-04"],
    ])("is sent with its precision when entered to the %s", async (precision, typed, sent) => {
      serveSubjects();
      mockedUpload.mockResolvedValue({ status: 201, data: document() });
      renderWithProviders(<UploadDocumentForm />);
      await userEvent.upload(screen.getByLabelText("File"), note());
      await userEvent.selectOptions(screen.getByLabelText("Precision"), precision);
      await userEvent.type(screen.getByLabelText("Document date"), typed);
      await userEvent.click(screen.getByRole("button", { name: "Upload" }));
      await screen.findByRole("status");
      const form = lastForm();
      expect(form.get("document_date")).toBe(sent);
      expect(form.get("document_date_precision")).toBe(precision);
    });

    it("needs a date once a precision is chosen, and uploads nothing until it has one", async () => {
      serveSubjects();
      renderWithProviders(<UploadDocumentForm />);
      await userEvent.upload(screen.getByLabelText("File"), note());
      await userEvent.selectOptions(screen.getByLabelText("Precision"), "day");
      await userEvent.click(screen.getByRole("button", { name: "Upload" }));
      expect(
        screen.getByText("Enter the document date, or choose “Not recorded”."),
      ).toBeInTheDocument();
      expect(screen.getByLabelText("Document date")).toBeInvalid();
      expect(mockedUpload).not.toHaveBeenCalled();
    });

    it("can be taken back by choosing 'Not recorded', and then nothing is sent", async () => {
      serveSubjects();
      mockedUpload.mockResolvedValue({ status: 201, data: document() });
      renderWithProviders(<UploadDocumentForm />);
      await userEvent.upload(screen.getByLabelText("File"), note());
      await userEvent.selectOptions(screen.getByLabelText("Precision"), "day");
      await userEvent.type(screen.getByLabelText("Document date"), "2024-03-04");
      await userEvent.selectOptions(screen.getByLabelText("Precision"), "");
      await userEvent.click(screen.getByRole("button", { name: "Upload" }));
      await screen.findByRole("status");
      expect(lastForm().has("document_date")).toBe(false);
    });

    it("is not carried over to the next document after an upload", async () => {
      serveSubjects();
      mockedUpload.mockResolvedValue({ status: 201, data: document() });
      renderWithProviders(<UploadDocumentForm />);
      await userEvent.upload(screen.getByLabelText("File"), note());
      await userEvent.selectOptions(screen.getByLabelText("Precision"), "day");
      await userEvent.type(screen.getByLabelText("Document date"), "2024-03-04");
      await userEvent.click(screen.getByRole("button", { name: "Upload" }));
      await screen.findByRole("status");
      expect(screen.getByLabelText("Precision")).toHaveValue("");
      expect(screen.queryByLabelText("Document date")).not.toBeInTheDocument();
    });

    it("explains a refusal of the date in the app's own words", async () => {
      serveSubjects();
      mockedUpload.mockRejectedValue(new ProblemError(problem(422, "invalid_document_date")));
      renderWithProviders(<UploadDocumentForm />);
      await userEvent.upload(screen.getByLabelText("File"), note());
      await userEvent.selectOptions(screen.getByLabelText("Precision"), "day");
      await userEvent.type(screen.getByLabelText("Document date"), "2024-03-04");
      await userEvent.click(screen.getByRole("button", { name: "Upload" }));
      const alert = await screen.findByRole("alert");
      expect(alert).toHaveTextContent(
        "The document date is not valid. Enter a real date that is not in the future.",
      );
      expect(alert).not.toHaveTextContent("Server wording");
    });

    it("is accessible with a precision chosen", async () => {
      serveSubjects();
      const { container } = renderWithProviders(<UploadDocumentForm />);
      await userEvent.selectOptions(screen.getByLabelText("Precision"), "month");
      await expectNoAxeViolations(container);
    });
  });
});
