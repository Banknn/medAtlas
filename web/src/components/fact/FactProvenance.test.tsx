import { screen } from "@testing-library/react";
import { setLanguage } from "@/core/i18n";
import { fact } from "@/core/test/fixtures";
import { renderWithProviders } from "@/core/test/render";
import { FactProvenance } from "./FactProvenance";

describe("FactProvenance", () => {
  it("links to the full provenance of the fact it describes", () => {
    renderWithProviders(<FactProvenance fact={fact({ id: "f-42" })} />);
    expect(screen.getByRole("link", { name: "See its full provenance" })).toHaveAttribute(
      "href",
      "/facts/f-42/provenance",
    );
  });

  it("says the link in Thai", async () => {
    await setLanguage("th");
    try {
      renderWithProviders(<FactProvenance fact={fact({ id: "f-42" })} />);
      expect(screen.getByRole("link", { name: "ดูที่มาฉบับเต็ม" })).toHaveAttribute(
        "href",
        "/facts/f-42/provenance",
      );
    } finally {
      await setLanguage("en");
    }
  });
});
