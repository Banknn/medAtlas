import { screen, within } from "@testing-library/react";
import { setLanguage } from "@/core/i18n";
import {
  fact,
  factHit,
  hybridHit,
  hybridMeaningHit,
  passageHit,
  searchDocument,
  semanticHit,
} from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { FactHit } from "./FactHit";
import { PassageHit } from "./PassageHit";

describe("PassageHit", () => {
  it("shows the passage as written with the matched words marked, and where it is", () => {
    const { container } = renderWithProviders(
      <ul>
        <PassageHit hit={passageHit()} />
      </ul>,
    );
    expect(container.querySelector("mark")).toHaveTextContent("chest pain");
    expect(container).toHaveTextContent("Admitted with chest pain on exertion.");
    expect(screen.getByText("From discharge-summary.txt")).toBeInTheDocument();
    expect(screen.getByText("Version 1")).toBeInTheDocument();
    expect(screen.getByText("Location s1/p2")).toBeInTheDocument();
  });

  it("links to the document at the segment, with the path made safe for an address", () => {
    renderWithProviders(
      <ul>
        <PassageHit
          hit={passageHit({
            segment_path: "s1/p2",
            document: searchDocument({ document_id: "d-9", version_id: "v-9" }),
          })}
        />
      </ul>,
    );
    expect(screen.getByRole("link", { name: "Open in the document" })).toHaveAttribute(
      "href",
      "/documents/d-9/versions/v-9?segment=s1%2Fp2",
    );
  });

  it("keeps why it matched one step away: the method, the score, and the words", async () => {
    renderWithProviders(
      <ul>
        <PassageHit hit={passageHit({ score: 0.4237, matched_terms: ["chest", "pain"] })} />
      </ul>,
    );
    const why = screen.getByText("Why it matched").closest("details");
    expect(why).not.toBeNull();
    const inside = within(why as HTMLElement);
    expect(inside.getByText("Found by keyword: whole words, no stemming.")).toBeInTheDocument();
    expect(inside.getByText("Score 0.424.")).toBeInTheDocument();
    expect(inside.getByText(/Words matched/)).toHaveTextContent("chest, pain");
  });

  it("shows a passage found by meaning as written, with no word marked and a similarity", () => {
    const { container } = renderWithProviders(
      <ul>
        <PassageHit hit={semanticHit({ score: 0.912345 })} />
      </ul>,
    );
    expect(container.querySelector("mark")).toBeNull();
    expect(container).toHaveTextContent("Admitted with chest pain on exertion.");
    const why = screen.getByText("Why it matched").closest("details");
    expect(why).not.toBeNull();
    const inside = within(why as HTMLElement);
    expect(
      inside.getByText(/Found by a likeness of character patterns, not by words/),
    ).toBeInTheDocument();
    expect(
      inside.getByText(/does not understand words, languages, or medicine/),
    ).toBeInTheDocument();
    expect(inside.getByText(/^Similarity 0\.912345\./)).toHaveTextContent(
      "not a probability, a clinical measurement, or evidence of relevance",
    );
    expect(inside.queryByText(/Words matched/)).not.toBeInTheDocument();
    expect(inside.queryByText(/^Score/)).not.toBeInTheDocument();
  });

  it("shows a passage that both methods placed with its words marked, its combined score, and each method's part", () => {
    const { container } = renderWithProviders(
      <ul>
        <PassageHit hit={hybridHit()} />
      </ul>,
    );
    expect(container.querySelector("mark")).toHaveTextContent("chest pain");
    const why = screen.getByText("Why it matched").closest("details");
    expect(why).not.toBeNull();
    const inside = within(why as HTMLElement);
    expect(inside.getByText(/Found by combining two lists/)).toBeInTheDocument();
    expect(inside.getByText(/^Combined score 0\.032266000\./)).toHaveTextContent(
      "not a probability, a clinical measurement, or evidence of relevance",
    );
    const parts = within(inside.getByRole("list")).getAllByRole("listitem");
    expect(parts.map((part) => part.textContent)).toEqual([
      "Words: rank 1, score 0.42",
      "Meaning: rank 2, similarity 0.912345",
    ]);
    expect(inside.getByText(/Words matched/)).toHaveTextContent("chest, pain");
  });

  it("shows a passage that only meaning placed without marked words or a list of them", () => {
    const { container } = renderWithProviders(
      <ul>
        <PassageHit hit={hybridMeaningHit()} />
      </ul>,
    );
    expect(container.querySelector("mark")).toBeNull();
    expect(container).toHaveTextContent("Swelling of both ankles.");
    const why = screen.getByText("Why it matched").closest("details") as HTMLElement;
    const parts = within(within(why).getByRole("list")).getAllByRole("listitem");
    expect(parts.map((part) => part.textContent)).toEqual(["Meaning: rank 3, similarity 0.500000"]);
    expect(within(why).queryByText(/Words matched/)).not.toBeInTheDocument();
  });

  it("shows a passage that only the keyword method placed with one contribution and its words", () => {
    renderWithProviders(
      <ul>
        <PassageHit
          hit={hybridHit({ contributions: [{ method: "keyword", rank: 4, score: 0.3 }] })}
        />
      </ul>,
    );
    const why = screen.getByText("Why it matched").closest("details") as HTMLElement;
    const parts = within(within(why).getByRole("list")).getAllByRole("listitem");
    expect(parts.map((part) => part.textContent)).toEqual(["Words: rank 4, score 0.3"]);
    expect(within(why).getByText(/Words matched/)).toBeInTheDocument();
  });

  it("shows the combined score with nine decimals, so two different scores never look equal", () => {
    renderWithProviders(
      <ul>
        <PassageHit hit={hybridMeaningHit({ score: 1 / 61 })} />
      </ul>,
    );
    expect(screen.getByText(/^Combined score 0\.016393443\./)).toBeInTheDocument();
  });

  it("gives the document date in a few words, not the explanation of relative times", () => {
    renderWithProviders(
      <ul>
        <PassageHit
          hit={passageHit({
            document: searchDocument({ document_date: { value: "2024-03", precision: "month" } }),
          })}
        />
      </ul>,
    );
    // The version page explains how relative times are worked out; a search hit is one line.
    expect(screen.getByText("Document date March 2024")).toBeInTheDocument();
    expect(screen.queryByText(/two weeks ago/)).not.toBeInTheDocument();
    expect(screen.queryByText(/worked out/)).not.toBeInTheDocument();
  });

  it("gives it in a few words in Thai too", async () => {
    await setLanguage("th");
    try {
      renderWithProviders(
        <ul>
          <PassageHit
            hit={passageHit({
              document: searchDocument({ document_date: { value: "2024-03", precision: "month" } }),
            })}
          />
        </ul>,
      );
      expect(screen.getByText(/^วันที่ของเอกสาร /)).toBeInTheDocument();
      expect(screen.queryByText(/สองสัปดาห์ก่อน/)).not.toBeInTheDocument();
    } finally {
      await setLanguage("en");
    }
  });

  it("shows no date line when the version has no recorded document date", () => {
    renderWithProviders(
      <ul>
        <PassageHit hit={passageHit()} />
      </ul>,
    );
    expect(screen.queryByText(/Document date/)).not.toBeInTheDocument();
  });

  it("shows markup in a document as text, and the document date when it has one", () => {
    const { container } = renderWithProviders(
      <ul>
        <PassageHit
          hit={passageHit({
            text: "<script>bad()</script> pain",
            highlights: [{ start: 23, end: 27 }],
            document: searchDocument({ document_date: { value: "2024-03", precision: "month" } }),
          })}
        />
      </ul>,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("mark")).toHaveTextContent("pain");
    expect(screen.getByText(/March 2024/)).toBeInTheDocument();
  });
});

describe("FactHit", () => {
  it("shows a fact as every screen shows one, with its state, and the words that matched", () => {
    const { container } = renderWithProviders(
      <ul>
        <FactHit
          hit={factHit({
            matched_fields: [
              {
                field: "condition_text",
                text: "type 2 diabetes mellitus",
                highlights: [{ start: 7, end: 15 }],
              },
            ],
          })}
        />
      </ul>,
    );
    expect(container.querySelector("mark")).toHaveTextContent("diabetes");
    const matched = screen.getByText("Matched in").parentElement as HTMLElement;
    expect(within(matched).getByText("Condition")).toBeInTheDocument();
    expect(matched).toHaveTextContent("type 2 diabetes mellitus");
    // Its origin and verification state are shown, as everywhere: a search never makes a fact look
    // confirmed.
    expect(container).toHaveTextContent(/unverified/i);
    expect(container).toHaveTextContent("Affirmed · About the subject · Current");
  });

  it("says plainly that the document negates a matched fact, or says it is about someone else", () => {
    renderWithProviders(
      <ul>
        <FactHit
          hit={factHit({ fact: fact({ polarity: "negated", experiencer: "family_member" }) })}
        />
      </ul>,
    );
    // A match on the words never hides what the document says about the thing.
    expect(screen.getByText(/Negated · About a family member/)).toBeInTheDocument();
  });

  it("links to the document it came from and to the fact in the review", () => {
    renderWithProviders(
      <ul>
        <FactHit hit={factHit()} />
      </ul>,
    );
    expect(screen.getByRole("link", { name: "Open the document" })).toHaveAttribute(
      "href",
      "/documents/d-1/versions/v-1",
    );
    expect(screen.getByRole("link", { name: "Review this fact" })).toHaveAttribute(
      "href",
      "/review?fact=f-1&state=unverified",
    );
  });
});
