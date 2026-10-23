import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { HttpResponse, http } from "msw";
import { expectNoAxeViolations } from "@/core/test/a11y";
import {
  apiPath,
  assignment,
  document,
  page,
  problem,
  subject,
  version,
} from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { server } from "@/core/test/server";
import { DocumentDetail } from "./DocumentDetail";

type Doc = ReturnType<typeof document>;
type Assignment = ReturnType<typeof assignment>;

const DOCUMENT = apiPath("/api/v1/documents/d-1");
const ASSIGNMENTS = `${DOCUMENT}/assignments`;

const alice = subject({ id: "s-1", display_label: "SYN-0001" });
const bob = subject({ id: "s-2", display_label: "SYN-0002" });

/** A fake server holding one document, so a test can act on it and see the screen follow. */
function serve(
  options: {
    document?: Doc;
    versions?: ReturnType<typeof version>[];
    assignments?: Assignment[];
    subjects?: ReturnType<typeof subject>[];
    moreSubjects?: boolean;
    /** What the document's subject is for; a subject read by id answers with it. */
    purpose?: "research" | "evaluation";
  } = {},
) {
  const state = {
    document: options.document ?? document(),
    versions: options.versions ?? [version()],
    assignments: options.assignments ?? [],
    posts: [] as unknown[],
  };
  server.use(
    http.get(DOCUMENT, () => HttpResponse.json(state.document)),
    http.get(`${DOCUMENT}/versions`, () => HttpResponse.json(page(state.versions))),
    http.get(ASSIGNMENTS, () => HttpResponse.json(page(state.assignments))),
    http.get(apiPath("/api/v1/subjects"), () =>
      HttpResponse.json(
        page(options.subjects ?? [alice, bob], options.moreSubjects ? "more" : null),
      ),
    ),
    http.get(apiPath("/api/v1/subjects/:subjectId"), ({ params }) =>
      HttpResponse.json(
        subject({
          id: String(params.subjectId),
          purpose: options.purpose ?? "research",
          ...(options.purpose === "evaluation" ? { synthetic_batch_id: "b-1" } : {}),
        }),
      ),
    ),
  );
  return state;
}

/** Make POSTed assignments succeed and update the fake server's document and history. */
function acceptAssignments(state: ReturnType<typeof serve>) {
  server.use(
    http.post(ASSIGNMENTS, async ({ request }) => {
      const body = (await request.json()) as {
        action: "assign" | "reassign";
        subject_id: string;
        reason?: string;
      };
      state.posts.push(body);
      const target = [alice, bob].find((s) => s.id === body.subject_id) ?? alice;
      const entry = assignment({
        id: `a-${state.assignments.length + 1}`,
        action: body.action,
        previous_subject_id: state.document.subject_id,
        previous_subject_display_label: state.document.subject_display_label,
        subject_id: target.id,
        subject_display_label: target.display_label,
        reason: body.reason ?? null,
      });
      state.assignments.push(entry);
      state.document = {
        ...state.document,
        subject_id: target.id,
        subject_display_label: target.display_label,
        subject_state: "assigned",
      };
      return HttpResponse.json(entry, { status: 201 });
    }),
  );
}

const assignedTo = (s: ReturnType<typeof subject>) =>
  document({ subject_id: s.id, subject_display_label: s.display_label, subject_state: "assigned" });

describe("DocumentDetail: the document and its versions", () => {
  it("shows what the document is, and every version with a download of its original bytes", async () => {
    serve({
      document: document({
        source_description: "Synthetic discharge summary",
        version_count: 2,
        latest_version: version({ id: "v-2", version_number: 2, original_filename: "latest.txt" }),
      }),
      versions: [
        version({
          id: "v-1",
          version_number: 1,
          original_filename: "first.txt",
          size_bytes: 12_400,
        }),
        version({ id: "v-2", version_number: 2, original_filename: "latest.txt", size_bytes: 800 }),
      ],
    });
    const { container } = renderWithProviders(<DocumentDetail documentId="d-1" />);

    expect(
      await screen.findByRole("heading", { level: 1, name: "latest.txt" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Discharge summary")).toBeInTheDocument();
    expect(screen.getByText("Synthetic discharge summary")).toBeInTheDocument();
    expect(screen.getByText("No subject")).toBeInTheDocument();

    const list = await screen.findByRole("list", {
      name: "Versions of this document, oldest first",
    });
    const items = within(list).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(items[0]).toHaveTextContent("first.txt");
    expect(items[0]).toHaveTextContent("12.4 kB");
    expect(items[0]).toHaveTextContent("text/plain");
    expect(items[1]).toHaveTextContent("latest.txt");
    expect(items[1]).toHaveTextContent("800 byte");

    const download = within(items[0] as HTMLElement).getByRole("link", {
      name: "Download first.txt, version 1",
    });
    expect(download).toHaveAttribute(
      "href",
      "http://api.test/api/v1/documents/d-1/versions/v-1/content",
    );
    expect(download).toHaveAttribute("download", "first.txt");
    // Each version can also be read in the app, as sections and paragraphs.
    expect(
      within(items[1] as HTMLElement).getByRole("link", { name: "Read latest.txt, version 2" }),
    ).toHaveAttribute("href", "/documents/d-1/versions/v-2");
    // The whole content hash is available to assistive technology, not just the shortened one.
    expect(screen.getAllByText(version().content_hash)).toHaveLength(2);
    expect(screen.getByText(/Original files are never changed/)).toBeInTheDocument();
    await expectNoAxeViolations(container);
  });

  it("shows each version's document date as recorded, or says none was", async () => {
    serve({
      document: document({
        version_count: 2,
        latest_version: version({ id: "v-2", version_number: 2 }),
      }),
      versions: [
        version({
          id: "v-1",
          version_number: 1,
          document_date: { value: "2024-03-04", precision: "day" },
        }),
        version({ id: "v-2", version_number: 2, original_filename: "second.txt" }),
      ],
    });
    renderWithProviders(<DocumentDetail documentId="d-1" />);
    const versions = await screen.findByRole("list", { name: /Versions of this document/ });
    const [first, second] = within(versions).getAllByRole("listitem");
    expect(first).toHaveTextContent("Document date: Mar 4, 2024");
    expect(second).toHaveTextContent("Document date: Not recorded");
  });

  it("explains an unknown document and links back to the list", async () => {
    server.use(
      http.get(DOCUMENT, () =>
        HttpResponse.json(problem(404, "document_not_found"), { status: 404 }),
      ),
    );
    renderWithProviders(<DocumentDetail documentId="d-1" />);
    expect(await screen.findByRole("heading", { name: "Document not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "All documents" })).toHaveAttribute(
      "href",
      "/documents",
    );
  });

  it("shows an error with retry for any other failure, and recovers", async () => {
    server.use(http.get(DOCUMENT, () => new HttpResponse(null, { status: 500 })));
    renderWithProviders(<DocumentDetail documentId="d-1" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("The document could not be loaded");

    serve();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(
      await screen.findByRole("heading", { level: 1, name: "discharge-summary.txt" }),
    ).toBeInTheDocument();
  });
});

describe("DocumentDetail: assigning an unassigned document", () => {
  it("says the document is retained but unusable until a person assigns it, and never suggests a subject", async () => {
    serve();
    const { container } = renderWithProviders(<DocumentDetail documentId="d-1" />);
    const panel = await screen.findByRole("region", { name: "Subject assignment" });
    expect(panel).toHaveTextContent("cannot be used for subject-specific work");
    expect(panel).toHaveTextContent("never suggests or infers a subject");
    // The subject starts unchosen: the app does not pre-select one.
    expect(await screen.findByLabelText("Subject")).toHaveValue("");
    await expectNoAxeViolations(container);
  });

  it("needs a subject to be chosen, and sends nothing without one", async () => {
    const state = serve();
    acceptAssignments(state);
    renderWithProviders(<DocumentDetail documentId="d-1" />);
    await screen.findByLabelText("Subject");
    await userEvent.click(screen.getByRole("button", { name: "Assign document" }));
    expect(screen.getByText("Choose a subject.")).toBeInTheDocument();
    expect(state.posts).toEqual([]);
  });

  it("records the assignment, then the screen follows: the document is assigned and the history shows it", async () => {
    const state = serve();
    acceptAssignments(state);
    renderWithProviders(<DocumentDetail documentId="d-1" />);

    await userEvent.selectOptions(await screen.findByLabelText("Subject"), "SYN-0001");
    await userEvent.type(screen.getByLabelText("Reason (optional)"), "Header names SYN-0001");
    await userEvent.click(screen.getByRole("button", { name: "Assign document" }));

    expect(await screen.findByText("Assignment recorded.")).toBeInTheDocument();
    expect(state.posts).toEqual([
      { action: "assign", subject_id: "s-1", reason: "Header names SYN-0001" },
    ]);

    // The document now has a subject, so the panel offers reassignment instead.
    expect(await screen.findByRole("button", { name: "Reassign document" })).toBeInTheDocument();
    const history = await screen.findByRole("list", { name: /Subject assignments/ });
    expect(within(history).getByText("Assigned to SYN-0001")).toBeInTheDocument();
    expect(within(history).getByText("Header names SYN-0001")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "SYN-0001" })).toHaveAttribute("href", "/subjects/s-1");
  });

  it("sends no reason when none was given", async () => {
    const state = serve();
    acceptAssignments(state);
    renderWithProviders(<DocumentDetail documentId="d-1" />);
    await userEvent.selectOptions(await screen.findByLabelText("Subject"), "SYN-0002");
    await userEvent.click(screen.getByRole("button", { name: "Assign document" }));
    await screen.findByText("Assignment recorded.");
    expect(state.posts).toEqual([{ action: "assign", subject_id: "s-2" }]);
  });

  it("explains a refusal in the app's own words", async () => {
    serve();
    server.use(
      http.post(ASSIGNMENTS, () =>
        HttpResponse.json(problem(409, "document_already_assigned"), { status: 409 }),
      ),
    );
    renderWithProviders(<DocumentDetail documentId="d-1" />);
    await userEvent.selectOptions(await screen.findByLabelText("Subject"), "SYN-0001");
    await userEvent.click(screen.getByRole("button", { name: "Assign document" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("already has a subject");
    expect(alert).not.toHaveTextContent("Server wording");
  });

  it("points to subject creation when there is no subject to assign to", async () => {
    serve({ subjects: [] });
    renderWithProviders(<DocumentDetail documentId="d-1" />);
    expect(await screen.findByText(/There are no subjects yet/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Create a subject" })).toHaveAttribute(
      "href",
      "/subjects",
    );
    expect(screen.queryByRole("button", { name: "Assign document" })).not.toBeInTheDocument();
  });

  it("says when only the first subjects are listed", async () => {
    serve({ moreSubjects: true });
    renderWithProviders(<DocumentDetail documentId="d-1" />);
    expect(await screen.findByText(/Only the first 100 subjects are listed/)).toBeInTheDocument();
  });
});

describe("DocumentDetail: reassigning an assigned document", () => {
  it("needs a subject and a reason, and sends nothing without them", async () => {
    const state = serve({ document: assignedTo(alice) });
    acceptAssignments(state);
    renderWithProviders(<DocumentDetail documentId="d-1" />);
    await screen.findByLabelText("Subject");

    await userEvent.click(screen.getByRole("button", { name: "Reassign document" }));
    expect(screen.getByText("Choose a subject.")).toBeInTheDocument();
    expect(screen.getByText("Give a reason for reassigning this document.")).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("Subject"), "SYN-0002");
    await userEvent.click(screen.getByRole("button", { name: "Reassign document" }));
    expect(screen.queryByText("Choose a subject.")).not.toBeInTheDocument();
    expect(screen.getByLabelText("Reason")).toBeInvalid();
    expect(state.posts).toEqual([]);
  });

  it("does not offer the subject the document already has", async () => {
    serve({ document: assignedTo(alice) });
    renderWithProviders(<DocumentDetail documentId="d-1" />);
    const picker = await screen.findByLabelText("Subject");
    expect(within(picker).queryByRole("option", { name: "SYN-0001" })).not.toBeInTheDocument();
    expect(within(picker).getByRole("option", { name: "SYN-0002" })).toBeInTheDocument();
  });

  it("explains that reassignment is recorded and is only possible while nothing is derived", async () => {
    serve({ document: assignedTo(alice) });
    renderWithProviders(<DocumentDetail documentId="d-1" />);
    const panel = await screen.findByRole("region", { name: "Subject assignment" });
    expect(panel).toHaveTextContent("recorded with a reason");
    expect(panel).toHaveTextContent("nothing has been derived");
  });

  it("records the reassignment with its reason, and the history keeps both entries", async () => {
    const state = serve({
      document: assignedTo(alice),
      assignments: [
        assignment({ id: "a-1", subject_id: "s-1", subject_display_label: "SYN-0001" }),
      ],
    });
    acceptAssignments(state);
    renderWithProviders(<DocumentDetail documentId="d-1" />);

    await userEvent.selectOptions(await screen.findByLabelText("Subject"), "SYN-0002");
    await userEvent.type(screen.getByLabelText("Reason"), "Wrong subject at upload");
    await userEvent.click(screen.getByRole("button", { name: "Reassign document" }));

    expect(await screen.findByText("Assignment recorded.")).toBeInTheDocument();
    expect(state.posts).toEqual([
      { action: "reassign", subject_id: "s-2", reason: "Wrong subject at upload" },
    ]);

    const history = await screen.findByRole("list", { name: /Subject assignments/ });
    const entries = await within(history).findAllByRole("listitem");
    expect(entries).toHaveLength(2); // the original assignment, then the reassignment, in order
    expect(entries[0]).toHaveTextContent("Assigned to SYN-0001");
    expect(entries[1]).toHaveTextContent("Reassigned from SYN-0001 to SYN-0002");
    expect(entries[1]).toHaveTextContent("Wrong subject at upload");
  });

  it("says why, in the app's own words, when conditions were extracted and the subject can no longer change", async () => {
    const state = serve({ document: assignedTo(alice) });
    server.use(
      http.post(ASSIGNMENTS, () =>
        HttpResponse.json(problem(409, "document_has_derived_data"), { status: 409 }),
      ),
    );
    renderWithProviders(<DocumentDetail documentId="d-1" />);

    await userEvent.selectOptions(await screen.findByLabelText("Subject"), "SYN-0002");
    await userEvent.type(screen.getByLabelText("Reason"), "Wrong subject at upload");
    await userEvent.click(screen.getByRole("button", { name: "Reassign document" }));

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(
      "This document already has extracted facts, so its subject can no longer be changed.",
    );
    expect(alert).not.toHaveTextContent("Server wording");
    expect(state.document.subject_display_label).toBe("SYN-0001"); // unchanged
  });

  it("says when there is nobody else to reassign the document to", async () => {
    serve({ document: assignedTo(alice), subjects: [alice] });
    renderWithProviders(<DocumentDetail documentId="d-1" />);
    expect(await screen.findByText(/There are no subjects yet/)).toBeInTheDocument();
  });
});

describe("DocumentDetail: assignment history", () => {
  it("says so when the document has never been assigned", async () => {
    serve();
    renderWithProviders(<DocumentDetail documentId="d-1" />);
    expect(await screen.findByText("This document has never been assigned.")).toBeInTheDocument();
  });

  it("shows an error with retry when the history cannot be loaded", async () => {
    serve();
    server.use(http.get(ASSIGNMENTS, () => new HttpResponse(null, { status: 500 })));
    renderWithProviders(<DocumentDetail documentId="d-1" />);
    expect(
      await screen.findByText("The history could not be loaded. Try again."),
    ).toBeInTheDocument();
  });

  describe("a document of an evaluation subject", () => {
    it("offers no new version and no change of subject, and says why", async () => {
      serve({ document: assignedTo(alice), purpose: "evaluation" });
      renderWithProviders(<DocumentDetail documentId="d-1" />);
      expect(await screen.findByText(/belongs to an evaluation subject/)).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "New version" })).not.toBeInTheDocument();
      expect(screen.queryByRole("heading", { name: "Add a new version" })).not.toBeInTheDocument();
      expect(screen.queryByRole("heading", { name: "Subject assignment" })).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Reassign document" })).not.toBeInTheDocument();
      // what can be read still can be: the versions and the history
      expect(await screen.findByRole("heading", { name: "Versions" })).toBeInTheDocument();
    });

    it("keeps the controls of a document of an ordinary subject", async () => {
      serve({ document: assignedTo(alice), purpose: "research" });
      renderWithProviders(<DocumentDetail documentId="d-1" />);
      expect(await screen.findByRole("button", { name: "New version" })).toBeInTheDocument();
      expect(screen.queryByText(/belongs to an evaluation subject/)).not.toBeInTheDocument();
    });

    it("keeps the controls of a document that has no subject", async () => {
      serve();
      renderWithProviders(<DocumentDetail documentId="d-1" />);
      expect(await screen.findByRole("button", { name: "New version" })).toBeInTheDocument();
    });
  });
});
