import type { Fact } from "./types";

/**
 * A short line naming a fact in the document's own words: the condition, the measurement with its
 * value and unit as written, or the medicine with its dose as stated. Nothing is converted or
 * completed; it is only the stated words, joined, for a list or a heading.
 */
export function factTitle(fact: Fact): string {
  switch (fact.fact_type) {
    case "condition":
      return fact.condition_text;
    case "observation":
      return [fact.name, fact.value_text, fact.unit].filter(Boolean).join(" ");
    case "medication_statement":
      return [fact.substance, fact.dose].filter(Boolean).join(" ");
  }
}
