import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, vi } from "vitest";
import { ProblemError } from "@/core/api/problem";
import { uploadForm } from "@/core/api/upload";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { problem, version } from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { AddVersionForm } from "./AddVersionForm";

vi.mock("@/core/api/upload", () => ({ uploadForm: vi.fn() }));
const mockedUpload = vi.mocked(uploadForm);

const revision = () => new File(["SYNTHETIC. Corrected."], "revised.txt", { type: "text/plain" });

afterEach(() => mockedUpload.mockReset());

describe("AddVersionForm", () => {
  it("is accessible and explains what a version is", async () => {
    const { container } = renderWithProviders(<AddVersionForm documentId="d-1" />);
    expect(screen.getByText(/does not create a duplicate/)).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("needs a file and uploads nothing without one", async () => {
    renderWithProviders(<AddVersionForm documentId="d-1" />);
    await userEvent.click(screen.getByRole("button", { name: "Add version" }));
    expect(screen.getByText("Choose a file to upload.")).toBeInTheDocument();
    expect(mockedUpload).not.toHaveBeenCalled();
  });

  it("uploads to this document and reports the version that was added", async () => {
    mockedUpload.mockResolvedValue({ status: 201, data: version({ version_number: 2 }) });
    renderWithProviders(<AddVersionForm documentId="d-1" />);
    await userEvent.upload(screen.getByLabelText("File"), revision());
    await userEvent.click(screen.getByRole("button", { name: "Add version" }));

    expect(await screen.findByRole("status")).toHaveTextContent("Added version 2.");
    const [url, sent] = mockedUpload.mock.calls[0] ?? [];
    expect(url).toBe("http://api.test/api/v1/documents/d-1/versions");
    const file = sent?.get("file");
    expect(file instanceof File && file.name).toBe("revised.txt");
  });

  it("says plainly when the document already had these exact bytes", async () => {
    mockedUpload.mockResolvedValue({ status: 200, data: version({ version_number: 1 }) });
    renderWithProviders(<AddVersionForm documentId="d-1" />);
    await userEvent.upload(screen.getByLabelText("File"), revision());
    await userEvent.click(screen.getByRole("button", { name: "Add version" }));

    const status = await screen.findByRole("status");
    expect(status).toHaveTextContent("already stored as version 1");
    expect(status).toHaveTextContent("Nothing was added.");
  });

  it("explains a refusal in the app's own words", async () => {
    mockedUpload.mockRejectedValue(new ProblemError(problem(415, "unsupported_media_type")));
    renderWithProviders(<AddVersionForm documentId="d-1" />);
    await userEvent.upload(screen.getByLabelText("File"), revision());
    await userEvent.click(screen.getByRole("button", { name: "Add version" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Only UTF-8 text");
  });

  describe("the document date", () => {
    it("is sent with the new version when entered, and not otherwise", async () => {
      mockedUpload.mockResolvedValue({ status: 201, data: version({ version_number: 2 }) });
      renderWithProviders(<AddVersionForm documentId="d-1" />);
      await userEvent.upload(screen.getByLabelText("File"), revision());
      await userEvent.selectOptions(screen.getByLabelText("Precision"), "month");
      await userEvent.type(screen.getByLabelText("Document date"), "2024-05");
      await userEvent.click(screen.getByRole("button", { name: "Add version" }));
      await screen.findByRole("status");
      const sent = mockedUpload.mock.calls[0]?.[1];
      expect(sent?.get("document_date")).toBe("2024-05");
      expect(sent?.get("document_date_precision")).toBe("month");

      await userEvent.upload(screen.getByLabelText("File"), revision());
      await userEvent.click(screen.getByRole("button", { name: "Add version" }));
      await screen.findByRole("status");
      const second = mockedUpload.mock.calls[1]?.[1];
      expect(second?.has("document_date")).toBe(false); // not carried over from the last upload
    });

    it("needs a date once a precision is chosen", async () => {
      renderWithProviders(<AddVersionForm documentId="d-1" />);
      await userEvent.upload(screen.getByLabelText("File"), revision());
      await userEvent.selectOptions(screen.getByLabelText("Precision"), "year");
      await userEvent.click(screen.getByRole("button", { name: "Add version" }));
      expect(
        screen.getByText("Enter the document date, or choose “Not recorded”."),
      ).toBeInTheDocument();
      expect(mockedUpload).not.toHaveBeenCalled();
    });

    it("says the date was not applied when the document already had these exact bytes", async () => {
      mockedUpload.mockResolvedValue({ status: 200, data: version({ version_number: 1 }) });
      renderWithProviders(<AddVersionForm documentId="d-1" />);
      await userEvent.upload(screen.getByLabelText("File"), revision());
      await userEvent.selectOptions(screen.getByLabelText("Precision"), "day");
      await userEvent.type(screen.getByLabelText("Document date"), "2024-03-04");
      await userEvent.click(screen.getByRole("button", { name: "Add version" }));
      const status = await screen.findByRole("status");
      expect(status).toHaveTextContent(
        "Nothing was added, and the date you entered was not applied",
      );
      expect(status).toHaveTextContent("a version keeps the date it was recorded with");
    });

    it("does not mention a date when none was entered for bytes already stored", async () => {
      mockedUpload.mockResolvedValue({ status: 200, data: version({ version_number: 1 }) });
      renderWithProviders(<AddVersionForm documentId="d-1" />);
      await userEvent.upload(screen.getByLabelText("File"), revision());
      await userEvent.click(screen.getByRole("button", { name: "Add version" }));
      const status = await screen.findByRole("status");
      expect(status).not.toHaveTextContent("date");
    });
  });
});
