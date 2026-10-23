import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DOCUMENT_TYPES } from "./api";
import { NO_FILTERS, type SearchFilters } from "./filters";
import { SearchFiltersRow } from "./SearchFiltersRow";

function renderRow(filters: SearchFilters = NO_FILTERS) {
  const changes: SearchFilters[] = [];
  const onClear = vi.fn();
  render(
    <SearchFiltersRow
      filters={filters}
      onChange={(update) => changes.push(update(filters))}
      onClear={onClear}
    />,
  );
  return { changes, onClear };
}

describe("SearchFiltersRow", () => {
  it("shows every document type checked when none is chosen, and nothing to clear", () => {
    renderRow();
    expect(screen.getAllByRole("checkbox")).toHaveLength(DOCUMENT_TYPES.length);
    for (const box of screen.getAllByRole("checkbox")) expect(box).toBeChecked();
    expect(screen.getByRole("button", { name: "Clear filters" })).toBeDisabled();
  });

  it("keeps the types left checked, and returns to 'every type' when all are checked again", async () => {
    const { changes } = renderRow();
    await userEvent.click(screen.getByRole("checkbox", { name: "Note" }));
    expect(changes.at(-1)?.types).toEqual(["discharge_summary", "lab_report", "letter", "other"]);
  });

  it("goes back to every type, which is no filter, when the last unchecked type is checked", async () => {
    const { changes } = renderRow({
      ...NO_FILTERS,
      types: ["discharge_summary", "lab_report", "letter", "other"],
    });
    await userEvent.click(screen.getByRole("checkbox", { name: "Note" }));
    expect(changes.at(-1)?.types).toEqual([]);
  });

  it("never lets the last checked type be unchecked, so a search is never over nothing", () => {
    renderRow({ ...NO_FILTERS, types: ["note"] });
    expect(screen.getByRole("checkbox", { name: "Note" })).toBeDisabled();
  });

  it("changes the state, and clears the filters", async () => {
    const { changes, onClear } = renderRow({
      ...NO_FILTERS,
      state: "rejected",
      from: "2024-01-01",
    });
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Facts" }), "all");
    expect(changes.at(-1)?.state).toBe("all");

    await userEvent.click(screen.getByRole("button", { name: "Clear filters" }));
    expect(onClear).toHaveBeenCalledOnce();
  });

  it("says what the dates do, including that undated things are kept", () => {
    renderRow();
    expect(
      screen.getByText(/A version or a fact with no date is not removed\./),
    ).toBeInTheDocument();
  });

  it("names the problem of a range that ends before it starts, on the field", () => {
    renderRow({ ...NO_FILTERS, from: "2024-05-01", to: "2024-04-01" });
    expect(
      screen.getByText("The end date is before the start date, so the dates are not applied."),
    ).toBeInTheDocument();
  });
});
