"""Rendering a subject's history as documents, with controlled noise, and the key for each one.

Four kinds of document are written: a clinic visit note, a laboratory report, a discharge summary,
and a referral letter. Each is built line by line, and a line that states something registers the
answer key entry for it in the same call, with the exact words (the quote) it was written in. So
the key is not recovered from the text afterwards: it is made together with it, and the key reader
(`golden_eval.read_golden_file`) then checks it against the real parser and the real resolver.

**Noise operators.** `Noise` says how often each runs at each level (0 to 3); they are listed with
their limits in docs/EVALUATION.md.

* abbreviation: a condition or a laboratory test is written by its short form ("HTN", "CRP");
* negation: a finding is written as absent ("Denies chest pain", "No evidence of pneumonia");
* hedging: a condition is written as unsure ("Possible", "cannot be excluded");
* family history: a condition is written as a relative's, present, past, or absent;
* unit variation: a quantity is written in another unit, converted by the generator (the key holds
  the number as written, and nothing converts it back);
* layout: Markdown or plain text, bullets, hard-wrapped lines, extra blank lines, trailing spaces;
* date precision: the recorded document date is a month only, or missing, so a relative time
  ("two weeks ago") cannot be placed and the key says so;
* unplaceable time: "on admission", which states a time the resolver cannot place.

None of this is clinical realism. It is enough variety to exercise the workflows (docs/PROJECT.md).
"""

import re
import textwrap
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from medatlas.extraction.type.golden import (
    ExpectedCondition,
    ExpectedEvent,
    ExpectedMedication,
    ExpectedObservation,
    ExpectedProcedure,
    ExpectedTime,
    GoldenDate,
    GoldenDocument,
)
from medatlas.synthetic.service import times
from medatlas.synthetic.service.history import DrugCourse, SubjectHistory
from medatlas.synthetic.service.rng import Rng
from medatlas.synthetic.service.times import DateForm, DocDate
from medatlas.synthetic.service.vocabulary import (
    ADMISSION_WORDS,
    CONDITIONS,
    DISCHARGE_WORDS,
    LABS,
    PLANNED_PHRASES,
    STOPPED_PHRASES,
    SYNTHETIC_LINE,
    TAKING_PHRASES,
    VISIT_WORDS,
    VITALS,
    ConditionTerm,
    Measure,
    ProcedureTerm,
)
from medatlas.synthetic.type.generator import DocumentKind, GenerationError

# One call reads up to 6,000 characters (`selector.GROUP_CHARS`, labels included); a generated
# document stays under this so it is always one call and a time may be quoted anywhere in it.
MAX_DOCUMENT_CHARS = 5_000
_WRAP_COLUMNS = 36


@dataclass(frozen=True)
class Noise:
    level: int
    abbreviation: int  # percent chance a short form is used, where one exists
    negated: int  # how many findings are written as absent
    hedged: int  # how many conditions are written as unsure
    family: int  # how many family-history statements
    unit_variation: int  # percent chance a quantity is written in another unit
    layout: int  # percent chance of each layout feature
    month_only_date: int  # percent chance the recorded document date is a month only
    no_date: int  # percent chance no document date is recorded
    unplaceable: int  # percent chance a time is written as "on admission"


NOISE: dict[int, Noise] = {
    0: Noise(0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    1: Noise(1, 25, 1, 1, 0, 20, 20, 0, 0, 0),
    2: Noise(2, 50, 2, 1, 1, 40, 50, 20, 0, 15),
    3: Noise(3, 75, 3, 2, 2, 60, 80, 20, 10, 30),
}


@dataclass(frozen=True)
class Context:
    rng: Rng
    noise: Noise
    history: SubjectHistory
    day: date  # the date of the document
    recorded: DocDate | None  # what a person records for it (None: no date recorded)
    facility: str


@dataclass(frozen=True)
class Rendered:
    key: GoldenDocument
    kind: DocumentKind


ProcedureHow = Literal["done", "in", "planned", "planned_for", "declined", "on_admission"]
RelativeUnit = Literal["day", "week", "month", "year"]

Role = Literal[
    "known",
    "presenting",
    "denied_symptom",
    "denied_diagnosis",
    "hedged",
    "family_past",
    "family_present",
    "family_absent",
]

# role -> (clause templates, polarity, experiencer, modality, certainty)
_ROLES: dict[Role, tuple[tuple[str, ...], str, str, str, str]] = {
    "known": (
        ("Known {c}", "Background of {c}", "{C}, long-standing"),
        "affirmed",
        "subject",
        "actual",
        "stated",
    ),
    "presenting": (("Presents with {c}", "Reports {c}"), "affirmed", "subject", "actual", "stated"),
    "denied_symptom": (
        ("Denies {c}", "No {c}", "Without {c}"),
        "negated",
        "subject",
        "actual",
        "stated",
    ),
    "denied_diagnosis": (
        ("No evidence of {c}", "{C} was ruled out"),
        "negated",
        "subject",
        "actual",
        "stated",
    ),
    "hedged": (
        ("Possible {c}", "Suspected {c}", "{C} cannot be excluded", "Likely {c}"),
        "affirmed",
        "subject",
        "actual",
        "hedged",
    ),
    "family_past": (
        ("The patient's mother had {c}", "The patient's sister had {c}"),
        "affirmed",
        "family_member",
        "historical",
        "stated",
    ),
    "family_present": (
        ("The patient's father has {c}", "The patient's brother has {c}"),
        "affirmed",
        "family_member",
        "actual",
        "stated",
    ),
    "family_absent": (
        ("No family history of {c}",),
        "negated",
        "family_member",
        "actual",
        "stated",
    ),
}


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def occurrences(quote: str, text: str) -> int:
    """How often `quote` occurs in `text`, whitespace aside (as the pipeline's locator counts)."""
    words = quote.split()
    if not words:
        return 0
    pattern = re.compile("(?=" + r"\s+".join(re.escape(word) for word in words) + ")")
    return sum(1 for _ in pattern.finditer(text))


class _Doc:
    """One document under construction: its paragraphs and the key entries of what they state."""

    def __init__(self, c: Context, *, markdown: bool) -> None:
        self.c = c
        self.rng = c.rng
        self.noise = c.noise
        self.markdown = markdown
        # Layout choices come first, in a fixed order, so every other draw is independent of them.
        self.bullets = self.rng.chance(c.noise.layout)
        self.wrap = self.rng.chance(c.noise.layout)
        self.extra_blank = self.rng.chance(c.noise.layout)
        self.trailing = self.rng.chance(c.noise.layout)
        self.upper = self.rng.chance(c.noise.layout)
        self._blocks: list[str] = []
        self.conditions: list[ExpectedCondition] = []
        self.observations: list[ExpectedObservation] = []
        self.medications: list[ExpectedMedication] = []
        self.procedures: list[ExpectedProcedure] = []
        self.events: list[ExpectedEvent] = []
        self._used_conditions: set[str] = set()

    # --- text ---------------------------------------------------------------------------------

    def title(self, text: str) -> None:
        self._blocks.append(f"# {text}" if self.markdown else text.upper())

    def block(
        self,
        heading: str | None,
        lines: list[str],
        *,
        listlike: bool = False,
        narrative: bool = False,
    ) -> None:
        """A heading and the lines under it. In plain text the heading is one more line of the
        paragraph (plain text has no sections); in Markdown it starts a section."""
        if not lines:
            return
        body: list[str] = []
        for line in lines:
            text = line
            if narrative and self.wrap:
                text = "\n".join(
                    textwrap.wrap(
                        text, _WRAP_COLUMNS, break_long_words=False, break_on_hyphens=False
                    )
                )
            if listlike and self.bullets:
                text = f"- {text}"
            if self.trailing and len(body) < len(lines) - 1 and self.rng.chance(50):
                text += "  "
            body.append(text)
        if heading is None:
            self._blocks.append("\n".join(body))
        elif self.markdown:
            self._blocks.append(f"## {heading}")
            self._blocks.append("\n".join(body))
        else:
            label = (heading.upper() if self.upper else heading) + ":"
            self._blocks.append("\n".join([label, *body]))

    def raw(self, lines: list[str]) -> None:
        """Lines that state nothing (the synthetic notice, a facility, a greeting)."""
        self._blocks.append("\n".join(lines))

    def text(self) -> str:
        separator = "\n\n\n" if self.extra_blank else "\n\n"
        return separator.join(self._blocks) + "\n"

    # --- words --------------------------------------------------------------------------------

    def short(self, name: str, abbreviation: str | None) -> str:
        if abbreviation is not None and self.rng.chance(self.noise.abbreviation):
            return abbreviation
        return name

    def date_words(
        self, day: date, *, clock: bool = False, coarse: bool = False
    ) -> tuple[str, ExpectedTime]:
        """`day` as a document would write it, and what that states."""
        if coarse:
            form: DateForm = self.rng.choice(("month_year", "year"))
            return times.stated(day, form)
        form = self.rng.choice(("iso", "iso", "day_month_year", "month_day_year"))
        stamp = f"{self.rng.between(6, 11):02d}:{self.rng.choice(('00', '15', '30', '45'))}"
        return times.stated(day, form, stamp if clock else None)

    # --- statements: each returns the line and registers the key entry --------------------------

    def condition(self, term: ConditionTerm, role: Role) -> str:
        templates, polarity, experiencer, modality, certainty = _ROLES[role]
        template = self.rng.choice(templates)
        wording = self.short(term.name, term.abbreviation)
        clause = template.format(c=wording, C=_cap(wording))
        stated = _cap(wording) if "{C}" in template else wording
        self._used_conditions.add(term.name)
        self.conditions.append(
            ExpectedCondition(
                quote=clause,
                condition=stated,
                polarity=polarity,  # type: ignore[arg-type]
                experiencer=experiencer,  # type: ignore[arg-type]
                modality=modality,  # type: ignore[arg-type]
                certainty=certainty,  # type: ignore[arg-type]
            )
        )
        return clause

    def free_conditions(self, kind: str) -> list[ConditionTerm]:
        """Terms of a kind that this document has not mentioned yet, in a fixed order."""
        return [t for t in CONDITIONS if t.kind == kind and t.name not in self._used_conditions]

    def noise_conditions(self) -> list[str]:
        """The negated and hedged findings this level asks for."""
        lines: list[str] = []
        for _ in range(self.noise.negated):
            if self.rng.chance(50):
                term = self.rng.choice(self.free_conditions("symptom"))
                lines.append(self.condition(term, "denied_symptom") + ".")
            else:
                term = self.rng.choice(self.free_conditions("acute"))
                lines.append(self.condition(term, "denied_diagnosis") + ".")
        for _ in range(self.noise.hedged):
            lines.append(
                self.condition(self.rng.choice(self.free_conditions("acute")), "hedged") + "."
            )
        return lines

    def family_lines(self) -> list[str]:
        lines: list[str] = []
        pool = [t for t in self.c.history.family if t.name not in self._used_conditions]
        for term in self.rng.sample(pool, self.noise.family):
            role: Role = self.rng.choice(("family_past", "family_present", "family_absent"))
            lines.append(self.condition(term, role) + ".")
        return lines

    def lab(self, measure: Measure, baseline: int, when: ExpectedTime) -> str:
        step = max(1, (measure.high - measure.low) // 8)
        units = min(measure.high, max(measure.low, baseline + self.rng.between(-step, step)))
        number = units / 10**measure.decimals
        name = self.short(measure.name, measure.abbreviation)
        unit, decimals, range_text = measure.unit, measure.decimals, measure.ref_text
        shown = number
        if measure.alt is not None and self.rng.chance(self.noise.unit_variation):
            alt = measure.alt
            shown, unit, decimals = number * alt.factor, alt.unit, alt.decimals
            range_text = f"{alt.low} - {alt.high}"
        flag: str | None = None
        high, low = measure.ref_high, measure.ref_low
        if high is not None and (number > high or (low is None and number >= high)):
            flag = "High"
        elif low is not None and number < low:
            flag = "Low"
        value = f"{shown:.{decimals}f}"
        line = " ".join(part for part in (name, value, unit, range_text, flag) if part)
        self.observations.append(
            ExpectedObservation(
                quote=line,
                name=name,
                value=value,
                unit=unit,
                reference_range=range_text,
                flag=flag,
                time=when,
            )
        )
        return line

    def vitals(self, when: ExpectedTime) -> list[str]:
        """Blood pressure and the vital signs that make a line each, all at the same time."""
        systolic, diastolic = self.rng.between(100, 178), self.rng.between(60, 105)
        value = f"{systolic}/{diastolic}"
        lines = [f"Blood pressure {value} mmHg"]
        self.observations.append(
            ExpectedObservation(
                quote=lines[0], name="Blood pressure", value=value, unit="mmHg", time=when
            )
        )
        for vital in VITALS:
            number = self.rng.between(vital.low, vital.high) / 10**vital.decimals
            shown, unit, decimals = number, vital.unit, vital.decimals
            if vital.alt is not None and self.rng.chance(self.noise.unit_variation):
                shown, unit, decimals = (
                    number * vital.alt.factor,
                    vital.alt.unit,
                    vital.alt.decimals,
                )
            text = f"{shown:.{decimals}f}"
            line = f"{vital.name} {text} {unit}"
            lines.append(line)
            self.observations.append(
                ExpectedObservation(quote=line, name=vital.name, value=text, unit=unit, time=when)
            )
        return lines

    def medication(self, course: DrugCourse) -> str | None:
        """The line for a course of medicine as of this document's date, or None if it is not
        worth a line (it ended long ago, or starts much later)."""
        today = self.c.day
        modality: Literal["actual", "historical", "planned"] = "actual"
        status: Literal["taking", "stopped", "planned"]
        when = times.not_stated()
        phrase: str
        if course.start > today:
            if (course.start - today).days > 120:
                return None
            status, modality, phrase = "planned", "planned", self.rng.choice(PLANNED_PHRASES)
        elif course.stop is None or course.stop > today:
            status = "taking"
            phrase = self.rng.choice(TAKING_PHRASES)
            if "{when}" in phrase and (today - course.start).days > 120:
                phrase = TAKING_PHRASES[0]  # a long-standing course is not "started on" a date
            if "{when}" in phrase:
                words, when = self.date_words(course.start)
                phrase = phrase.format(when=words)
        else:
            if (today - course.stop).days > 400:
                return None
            status, modality = "stopped", "historical"
            words, when = self.date_words(course.stop)
            phrase = self.rng.choice(STOPPED_PHRASES).format(when=words)
        terse = self.rng.chance(self.noise.layout // 4)
        dose = None if terse else course.dose
        route = None if terse else course.drug.route
        frequency = None if terse else course.frequency
        base = " ".join(part for part in (course.drug.name, dose, route, frequency) if part)
        line = f"{base}, {phrase}"
        self.medications.append(
            ExpectedMedication(
                quote=line,
                substance=course.drug.name,
                dose=dose,
                route=route,
                frequency=frequency,
                status=status,
                modality=modality,
                time=when,
            )
        )
        return line

    def procedure(self, term: ProcedureTerm, how: ProcedureHow, day: date) -> str:
        article = _cap(term.article)
        polarity: Literal["affirmed", "negated"] = "affirmed"
        modality: Literal["actual", "planned"] = "actual"
        if how == "done":
            words, when = self.date_words(day)
            quote = f"{article} {term.name} was done on {words}"
        elif how == "in":
            words, when = self.date_words(day, coarse=True)
            quote = f"{article} {term.name} was done in {words}"
        elif how == "planned":
            when, modality = times.not_stated(), "planned"
            quote = f"{article} {term.name} is planned"
        elif how == "planned_for":
            words, when = self.date_words(day)
            modality = "planned"
            quote = f"{article} {term.name} is planned for {words}"
        elif how == "declined":
            when, polarity = times.not_stated(), "negated"
            quote = f"{article} {term.name} was declined by the patient"
        else:
            when = times.unplaceable("on admission")
            quote = f"{article} {term.name} was done on admission"
        self.procedures.append(
            ExpectedProcedure(
                quote=quote, procedure=term.name, polarity=polarity, modality=modality, time=when
            )
        )
        return quote

    def event(self, words: str, time: ExpectedTime, quote: str) -> str:
        self.events.append(ExpectedEvent(quote=quote, event=words, time=time))
        return quote

    # --- the key ------------------------------------------------------------------------------

    def finish(
        self, key: str, purpose: str, media_type: Literal["text/plain", "text/markdown"]
    ) -> GoldenDocument:
        text = self.text()
        if len(text) > MAX_DOCUMENT_CHARS:
            raise GenerationError("a generated document is longer than one extraction call reads")
        quotes = [
            item.quote
            for group in (
                self.conditions,
                self.observations,
                self.medications,
                self.procedures,
                self.events,
            )
            for item in group
        ]
        for quote in quotes:
            if occurrences(quote, text) != 1:
                raise GenerationError("a statement's words are not unique in their document")
        recorded = self.c.recorded
        return GoldenDocument(
            key=key,
            purpose=purpose,
            media_type=media_type,
            text=text,
            document_date=(
                GoldenDate(value=recorded.text(), precision=recorded.precision)
                if recorded is not None
                else None
            ),
            annotated=["conditions", "observations", "medications", "procedures", "events"],
            expected=self.conditions,
            expected_observations=self.observations,
            expected_medications=self.medications,
            expected_procedures=self.procedures,
            expected_events=self.events,
        )


# --- the four kinds -----------------------------------------------------------------------------


def _medication_lines(d: _Doc) -> list[str]:
    lines = [d.medication(course) for course in d.c.history.courses]
    return [line for line in lines if line is not None]


def _known_lines(d: _Doc, count: int) -> list[str]:
    lines: list[str] = []
    for term, year in d.c.history.chronic[:count]:
        line = d.condition(term, "known")
        lines.append(f"{line}, diagnosed in {year}." if d.rng.chance(40) else f"{line}.")
    return lines


def _visit(c: Context, key: str, purpose: str) -> GoldenDocument:
    d = _Doc(c, markdown=c.rng.chance(c.noise.layout))
    d.title("Outpatient visit note")
    words, when = d.date_words(c.day)
    seen = d.event(VISIT_WORDS, when, f"{VISIT_WORDS} on {words}")
    d.raw([SYNTHETIC_LINE, f"Facility: {c.facility}", seen])
    history = _known_lines(d, d.rng.between(1, len(c.history.chronic)))
    history += d.noise_conditions() + d.family_lines()
    if c.noise.negated == 0 and c.noise.hedged == 0 and d.rng.chance(50):
        history.append(d.condition(d.rng.choice(d.free_conditions("symptom")), "presenting") + ".")
    d.block("History", history, listlike=True, narrative=True)
    vit_words, vit_when = d.date_words(c.day)
    d.block("Examination", [f"Vital signs recorded on {vit_words}:", *d.vitals(vit_when)])
    d.block("Medications", _medication_lines(d), listlike=True)
    plan: list[str] = []
    if c.history.planned_procedure is not None:
        options: tuple[ProcedureHow, ...] = ("planned", "planned_for", "declined")
        how = d.rng.choice(options)
        plan.append(
            d.procedure(
                c.history.planned_procedure, how, c.day + timedelta(days=d.rng.between(14, 90))
            )
            + "."
        )
    if c.history.past_procedures and d.rng.chance(60):
        past = d.rng.choice(c.history.past_procedures)
        plan.append(d.procedure(past.term, "in", past.day) + ".")
    d.block("Plan", plan, listlike=True, narrative=True)
    return d.finish(key, purpose, "text/markdown" if d.markdown else "text/plain")


def _lab(c: Context, key: str, purpose: str) -> GoldenDocument:
    d = _Doc(c, markdown=c.rng.chance(c.noise.layout))
    d.title("Laboratory report")
    d.raw([SYNTHETIC_LINE, f"Facility: {c.facility}"])
    words, when = d.date_words(c.day, clock=True)
    d.block("Specimen", [f"Collected: {words}"])
    indices = d.rng.sample(range(len(LABS)), d.rng.between(4, 8))
    lines = [d.lab(LABS[i], c.history.baselines[i], when) for i in sorted(indices)]
    d.block("Results", lines)
    return d.finish(key, purpose, "text/markdown" if d.markdown else "text/plain")


def _discharge(c: Context, key: str, purpose: str) -> GoldenDocument:
    assert c.history.admission is not None  # noqa: S101  (a discharge summary exists only with one)
    admitted, discharged = c.history.admission
    d = _Doc(c, markdown=c.rng.chance(c.noise.layout))
    d.title("Discharge summary")
    d.raw([SYNTHETIC_LINE, f"Facility: {c.facility}"])
    in_words, in_when = d.date_words(admitted)
    out_words, out_when = d.date_words(discharged)
    d.block(
        "Admission",
        [
            d.event(ADMISSION_WORDS, in_when, f"{ADMISSION_WORDS}: {in_words}"),
            d.event(DISCHARGE_WORDS, out_when, f"{DISCHARGE_WORDS}: {out_words}"),
        ],
    )
    diagnoses = _known_lines(d, d.rng.between(1, len(c.history.chronic)))
    diagnoses += d.noise_conditions() + d.family_lines()
    d.block("Diagnoses", diagnoses, listlike=True, narrative=True)
    stay: list[str] = []
    if c.history.past_procedures:
        if d.rng.chance(c.noise.unplaceable):
            stay.append(
                d.procedure(c.history.past_procedures[0].term, "on_admission", admitted) + "."
            )
        else:
            stay.append(
                d.procedure(c.history.past_procedures[0].term, "done", admitted + timedelta(days=1))
                + "."
            )
    d.block("Procedures", stay, listlike=True, narrative=True)
    if d.rng.chance(c.noise.unplaceable):
        header, result_time = "Results on admission:", times.unplaceable("on admission")
    else:
        result_words, result_time = d.date_words(admitted)
        header = f"Results taken on {result_words}:"
    indices = sorted(d.rng.sample(range(len(LABS)), d.rng.between(1, 3)))
    d.block(
        "Results", [header, *[d.lab(LABS[i], c.history.baselines[i], result_time) for i in indices]]
    )
    d.block("Medicines at discharge", _medication_lines(d), listlike=True)
    return d.finish(key, purpose, "text/markdown" if d.markdown else "text/plain")


def _referral(c: Context, key: str, purpose: str) -> GoldenDocument:
    d = _Doc(c, markdown=False)
    d.title("Referral letter")
    dated = d.date_words(c.day)[0]
    d.raw([SYNTHETIC_LINE, f"Facility: {c.facility}", f"Dated {dated}", "Dear Colleague,"])
    units: tuple[RelativeUnit, ...] = ("week", "week", "month")
    unit = d.rng.choice(units)
    count = d.rng.between(1, 4) if unit == "week" else d.rng.between(1, 3)
    words, when = times.relative(unit, count, c.recorded, spelled=d.rng.chance(50))
    seen = d.event(VISIT_WORDS.lower(), when, f"{VISIT_WORDS.lower()} {words}")
    d.block(None, [f"I write about a patient who was {seen}."], narrative=True)
    findings = _known_lines(d, d.rng.between(1, len(c.history.chronic)))
    findings += d.noise_conditions() + d.family_lines()
    d.block(None, findings, narrative=True)
    d.block("Current medicines", _medication_lines(d), listlike=True)
    plan: list[str] = []
    if c.history.planned_procedure is not None:
        plan.append(
            d.procedure(
                c.history.planned_procedure,
                "planned_for",
                c.day + timedelta(days=d.rng.between(14, 90)),
            )
            + "."
        )
    d.block(None, plan, narrative=True)
    d.raw(["Yours sincerely,", "Dr A. Example"])
    return d.finish(key, purpose, "text/plain")


RENDERERS = {"visit": _visit, "lab": _lab, "discharge": _discharge, "referral": _referral}
