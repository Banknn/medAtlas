import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { setLanguage } from "@/core/i18n";
import { expectNoAxeViolations } from "@/core/test/a11y";
import { SearchModeChoice } from "./SearchModeChoice";

describe("SearchModeChoice", () => {
  it("offers the three modes, and says which is in use", async () => {
    const { container } = render(<SearchModeChoice mode="keyword" onChange={() => undefined} />);
    const group = screen.getByRole("group", { name: "How to search" });
    expect(group).toBeInTheDocument();
    expect(screen.getAllByRole("radio")).toHaveLength(3);
    expect(
      screen.getByRole("radio", { name: "By words and meaning (test-only)" }),
    ).not.toBeChecked();
    expect(screen.getByRole("radio", { name: "By words" })).toBeChecked();
    expect(screen.getByRole("radio", { name: "By meaning (test-only)" })).not.toBeChecked();
    await expectNoAxeViolations(container);
  });

  it("asks for the other mode when it is chosen", async () => {
    const onChange = vi.fn();
    render(<SearchModeChoice mode="keyword" onChange={onChange} />);
    await userEvent.click(screen.getByRole("radio", { name: "By meaning (test-only)" }));
    expect(onChange).toHaveBeenCalledExactlyOnceWith("semantic");
  });

  it("asks for both methods when that is chosen", async () => {
    const onChange = vi.fn();
    render(<SearchModeChoice mode="keyword" onChange={onChange} />);
    await userEvent.click(screen.getByRole("radio", { name: "By words and meaning (test-only)" }));
    expect(onChange).toHaveBeenCalledExactlyOnceWith("hybrid");
  });

  it("is available in Thai", async () => {
    await setLanguage("th");
    try {
      render(<SearchModeChoice mode="semantic" onChange={() => undefined} />);
      expect(screen.getByRole("group", { name: "วิธีค้นหา" })).toBeInTheDocument();
      expect(screen.getByRole("radio", { name: "ตามความหมาย (สำหรับทดสอบ)" })).toBeChecked();
      expect(
        screen.getByRole("radio", { name: "ตามถ้อยคำและความหมาย (สำหรับทดสอบ)" }),
      ).toBeInTheDocument();
    } finally {
      await setLanguage("en");
    }
  });
});
