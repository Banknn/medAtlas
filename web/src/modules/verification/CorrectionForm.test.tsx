import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expectNoAxeViolations } from "@/core/test/a11y";
import {
  eventFact,
  fact,
  medicationFact,
  observationFact,
  procedureFact,
} from "@/core/test/fixtures";
import { CorrectionForm } from "./CorrectionForm";

type Facts =
  | ReturnType<typeof fact>
  | ReturnType<typeof observationFact>
  | ReturnType<typeof medicationFact>
  | ReturnType<typeof procedureFact>
  | ReturnType<typeof eventFact>;

function renderForm(subject: Facts, props: { busy?: boolean; serverError?: string } = {}) {
  const onSubmit = vi.fn();
  const onCancel = vi.fn();
  const view = render(
    <CorrectionForm
      fact={subject}
      busy={props.busy ?? false}
      serverError={props.serverError}
      onSubmit={onSubmit}
      onCancel={onCancel}
    />,
  );
  return { ...view, onSubmit, onCancel };
}

const reasonBox = () => screen.getByRole("textbox", { name: /Reason/ });
const save = () => userEvent.click(screen.getByRole("button", { name: "Save correction" }));

describe("CorrectionForm: a condition", () => {
  it("starts from what the fact says now and puts the cursor at the top of the form", () => {
    renderForm(fact({ polarity: "negated", modality: "historical", certainty: "hedged" }));
    expect(screen.getByRole("heading", { name: "Correct this fact" })).toHaveFocus();
    expect(screen.getByRole("textbox", { name: "Condition" })).toHaveValue(
      "type 2 diabetes mellitus",
    );
    expect(screen.getByRole("combobox", { name: "Present or absent" })).toHaveValue("negated");
    expect(screen.getByRole("combobox", { name: "About whom" })).toHaveValue("subject");
    expect(screen.getByRole("combobox", { name: "When" })).toHaveValue("historical");
    expect(screen.getByRole("combobox", { name: "How sure the document is" })).toHaveValue(
      "hedged",
    );
    // A condition has no time, so there is nothing to say about one.
    expect(screen.queryByText(/The time stays as it was read/)).toBeNull();
  });

  it("sends the whole content the new revision should have, trimmed, with the reason", async () => {
    const { onSubmit } = renderForm(fact());
    const condition = screen.getByRole("textbox", { name: "Condition" });
    await userEvent.clear(condition);
    await userEvent.type(condition, "  type 2 diabetes  ");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "When" }), "historical");
    await userEvent.type(reasonBox(), "  The note says it resolved  ");
    await save();
    expect(onSubmit).toHaveBeenCalledWith(
      {
        fact_type: "condition",
        condition_text: "type 2 diabetes",
        polarity: "affirmed",
        experiencer: "subject",
        modality: "historical",
        certainty: "stated",
      },
      "The note says it resolved",
    );
  });

  it("will not send a correction that changes nothing, or one without a reason", async () => {
    const { onSubmit } = renderForm(fact());
    await save();
    expect(await screen.findByText("Give a reason.")).toBeVisible();
    expect(onSubmit).not.toHaveBeenCalled();

    await userEvent.type(reasonBox(), "Looks right");
    await save();
    expect(
      await screen.findByText("Nothing has changed yet. Change something, or cancel."),
    ).toBeVisible();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("will not send an empty condition or one the database could not hold", async () => {
    const { onSubmit } = renderForm(fact());
    const condition = screen.getByRole("textbox", { name: "Condition" });
    await userEvent.clear(condition);
    await userEvent.type(reasonBox(), "Why");
    await save();
    expect(await screen.findByText("Fill this in.")).toBeVisible();
    expect(condition).toHaveAttribute("aria-invalid", "true");

    fireEvent.change(condition, { target: { value: "x".repeat(501) } });
    await save();
    expect(await screen.findByText("This is too long.")).toBeVisible();

    fireEvent.change(condition, { target: { value: "x".repeat(500) } });
    await save();
    expect(onSubmit).toHaveBeenCalledOnce();
  });

  it("holds the reason to 1000 characters", async () => {
    const { onSubmit } = renderForm(fact());
    await userEvent.type(screen.getByRole("textbox", { name: "Condition" }), "!");
    fireEvent.change(reasonBox(), { target: { value: "r".repeat(1001) } });
    await save();
    expect(await screen.findByText("This is too long.")).toBeVisible();
    expect(onSubmit).not.toHaveBeenCalled();
  });
});

describe("CorrectionForm: an observation", () => {
  it("starts from the value as written and says the time stays as it was read", () => {
    renderForm(observationFact());
    expect(screen.getByRole("textbox", { name: "What was measured" })).toHaveValue("Haemoglobin");
    expect(screen.getByRole("textbox", { name: "Value as written" })).toHaveValue("118");
    expect(screen.getByRole("textbox", { name: "Unit as written" })).toHaveValue("g/L");
    expect(screen.getByRole("textbox", { name: "Reference range as stated" })).toHaveValue(
      "120 - 155",
    );
    expect(screen.getByRole("textbox", { name: "Flag as stated" })).toHaveValue("Low");
    expect(
      screen.getByText("The time stays as it was read. If it is wrong, reject the fact."),
    ).toBeVisible();
    // The quoted words and the time are not fields.
    expect(screen.queryByRole("textbox", { name: /time|quote|date/i })).toBeNull();
  });

  it("sends a blank optional text as none and never computes a value or a flag", async () => {
    const { onSubmit } = renderForm(observationFact());
    const value = screen.getByRole("textbox", { name: "Value as written" });
    await userEvent.clear(value);
    await userEvent.type(value, "119");
    await userEvent.clear(screen.getByRole("textbox", { name: "Unit as written" }));
    await userEvent.clear(screen.getByRole("textbox", { name: "Flag as stated" }));
    await userEvent.type(reasonBox(), "Misread");
    await save();
    expect(onSubmit).toHaveBeenCalledWith(
      {
        fact_type: "observation",
        name: "Haemoglobin",
        value_text: "119",
        unit: null,
        reference_range: "120 - 155",
        flag: null,
        polarity: "affirmed",
        experiencer: "subject",
        modality: "actual",
        certainty: "stated",
      },
      "Misread",
    );
  });

  it("requires a name and a value", async () => {
    const { onSubmit } = renderForm(observationFact());
    await userEvent.clear(screen.getByRole("textbox", { name: "What was measured" }));
    await userEvent.clear(screen.getByRole("textbox", { name: "Value as written" }));
    await userEvent.type(reasonBox(), "Why");
    await save();
    expect(await screen.findAllByText("Fill this in.")).toHaveLength(2);
    expect(onSubmit).not.toHaveBeenCalled();
  });
});

describe("CorrectionForm: a medication statement", () => {
  it("starts from the dose and the status as stated, with the words that state it", () => {
    renderForm(medicationFact());
    expect(screen.getByRole("textbox", { name: "Medicine" })).toHaveValue("Metformin");
    expect(screen.getByRole("textbox", { name: "Dose as stated" })).toHaveValue("500 mg");
    expect(screen.getByRole("combobox", { name: "Use as stated" })).toHaveValue("taking");
    expect(screen.getByRole("textbox", { name: "Words that state it" })).toHaveValue("resumed");
  });

  it("asks for the words when a status is chosen, and has none when the document does not say", async () => {
    const { onSubmit } = renderForm(medicationFact({ status: null, status_text: null }));
    expect(screen.getByRole("combobox", { name: "Use as stated" })).toHaveValue("");
    expect(screen.queryByRole("textbox", { name: "Words that state it" })).toBeNull();

    await userEvent.selectOptions(
      screen.getByRole("combobox", { name: "Use as stated" }),
      "stopped",
    );
    await userEvent.type(reasonBox(), "Held");
    await save();
    expect(
      await screen.findByText(
        "Give the words that state it, or choose “The document does not say”.",
      ),
    ).toBeVisible();
    expect(onSubmit).not.toHaveBeenCalled();

    await userEvent.type(screen.getByRole("textbox", { name: "Words that state it" }), "held");
    await save();
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        fact_type: "medication_statement",
        status: "stopped",
        status_text: "held",
      }),
      "Held",
    );
  });

  it("drops the words with the status when the document does not say", async () => {
    const { onSubmit } = renderForm(medicationFact());
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Use as stated" }), "");
    expect(screen.queryByRole("textbox", { name: "Words that state it" })).toBeNull();
    await userEvent.type(reasonBox(), "Not stated");
    await save();
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ status: null, status_text: null, substance: "Metformin" }),
      "Not stated",
    );
  });
});

describe("CorrectionForm: a procedure and an event", () => {
  it("starts from the procedure as the document words it, with a note that the time stays", () => {
    renderForm(procedureFact({ modality: "planned" }));
    expect(screen.getByRole("textbox", { name: "Procedure" })).toHaveValue("Appendectomy");
    expect(screen.getByRole("combobox", { name: "When" })).toHaveValue("planned");
    expect(screen.getByText(/The time stays as it was read/)).toBeVisible();
    expect(screen.queryByRole("textbox", { name: "Condition" })).toBeNull();
  });

  it("sends a corrected procedure as its own kind, with nothing of another kind", async () => {
    const { onSubmit } = renderForm(procedureFact());
    const box = screen.getByRole("textbox", { name: "Procedure" });
    await userEvent.clear(box);
    await userEvent.type(box, " Appendicectomy ");
    await userEvent.type(reasonBox(), "The document spells it this way");
    await save();
    expect(onSubmit).toHaveBeenCalledWith(
      {
        fact_type: "procedure",
        procedure_text: "Appendicectomy",
        polarity: "affirmed",
        experiencer: "subject",
        modality: "historical",
        certainty: "stated",
      },
      "The document spells it this way",
    );
  });

  it("sends a corrected event as its own kind", async () => {
    const { onSubmit } = renderForm(eventFact());
    expect(screen.getByRole("textbox", { name: "Event" })).toHaveValue("Admitted");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "When" }), "planned");
    await userEvent.type(reasonBox(), "It is booked, not done");
    await save();
    expect(onSubmit).toHaveBeenCalledWith(
      {
        fact_type: "event",
        event_text: "Admitted",
        polarity: "affirmed",
        experiencer: "subject",
        modality: "planned",
        certainty: "stated",
      },
      "It is booked, not done",
    );
  });

  it("requires the words and holds them to what the database holds", async () => {
    const { onSubmit } = renderForm(procedureFact());
    const box = screen.getByRole("textbox", { name: "Procedure" });
    await userEvent.clear(box);
    await userEvent.type(reasonBox(), "Because");
    await save();
    expect(await screen.findByText("Fill this in.")).toBeVisible();
    fireEvent.change(box, { target: { value: "x".repeat(501) } });
    await save();
    expect(await screen.findByText("This is too long.")).toBeVisible();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("will not send a procedure or event that is unchanged", async () => {
    const { onSubmit } = renderForm(eventFact());
    await userEvent.type(reasonBox(), "Looks right");
    await save();
    expect(
      await screen.findByText("Nothing has changed yet. Change something, or cancel."),
    ).toBeVisible();
    expect(onSubmit).not.toHaveBeenCalled();
  });
});

describe("CorrectionForm: saving, cancelling, and accessibility", () => {
  it("shows what the server said and stops the buttons while saving", () => {
    renderForm(fact(), { busy: true, serverError: "The correction changes nothing." });
    expect(screen.getByRole("alert")).toHaveTextContent("The correction changes nothing.");
    expect(screen.getByRole("button", { name: "Saving…" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
  });

  it("is cancelled with Cancel and with Escape, but not while saving", async () => {
    const first = renderForm(fact());
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(first.onCancel).toHaveBeenCalledOnce();
    await userEvent.type(screen.getByRole("textbox", { name: "Condition" }), "{Escape}");
    expect(first.onCancel).toHaveBeenCalledTimes(2);
    first.unmount();

    const busy = renderForm(fact(), { busy: true });
    await userEvent.type(screen.getByRole("textbox", { name: "Condition" }), "{Escape}");
    expect(busy.onCancel).not.toHaveBeenCalled();
  });

  it("has no accessibility violations, with and without errors", async () => {
    const { container } = renderForm(medicationFact());
    await expectNoAxeViolations(container);
    await save();
    await screen.findByText("Give a reason.");
    await expectNoAxeViolations(container);
  });
});
