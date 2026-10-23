"""The invented lists the generator draws its words and numbers from.

Nothing here comes from a dataset of real records. The terms are common textbook words for common
findings, chosen so a document reads like a document; the numbers are drawn from wide, made-up
ranges; the doses are the plain strings a medication list would print. None of it says what a
person should do. A change to any list changes what a seed produces, so it is a new generator
version (`GENERATOR_VERSION`).
"""

from dataclasses import dataclass
from typing import Literal

ConditionKind = Literal["chronic", "acute", "symptom"]


@dataclass(frozen=True)
class ConditionTerm:
    name: str
    abbreviation: str | None
    kind: ConditionKind


CONDITIONS: tuple[ConditionTerm, ...] = (
    ConditionTerm("hypertension", "HTN", "chronic"),
    ConditionTerm("type 2 diabetes mellitus", "T2DM", "chronic"),
    ConditionTerm("asthma", None, "chronic"),
    ConditionTerm("chronic kidney disease stage 3", "CKD stage 3", "chronic"),
    ConditionTerm("obesity", None, "chronic"),
    ConditionTerm("knee osteoarthritis", None, "chronic"),
    ConditionTerm("anaemia", None, "chronic"),
    ConditionTerm("migraine", None, "chronic"),
    ConditionTerm("breast cancer", None, "chronic"),
    ConditionTerm("diabetic retinopathy", None, "chronic"),
    ConditionTerm("pneumonia", None, "acute"),
    ConditionTerm("pulmonary embolism", None, "acute"),
    ConditionTerm("urinary tract infection", "UTI", "acute"),
    ConditionTerm("appendicitis", None, "acute"),
    ConditionTerm("viral pharyngitis", None, "acute"),
    ConditionTerm("chest pain", None, "symptom"),
    ConditionTerm("shortness of breath", "SOB", "symptom"),
    ConditionTerm("cough", None, "symptom"),
    ConditionTerm("fever", None, "symptom"),
    ConditionTerm("back pain", None, "symptom"),
    ConditionTerm("peripheral oedema", None, "symptom"),
)

# --- measurements ----------------------------------------------------------------------------


@dataclass(frozen=True)
class AltUnit:
    """The same quantity in another unit: the value is converted by `factor` and written again."""

    unit: str
    factor: float
    decimals: int
    low: str | None  # the reference range in this unit, as printed
    high: str | None


@dataclass(frozen=True)
class Measure:
    name: str
    unit: str
    low: int  # the drawn value runs from `low` to `high`, in steps of 10 ** -decimals
    high: int
    decimals: int
    ref_low: float | None
    ref_high: float | None
    ref_text: str
    alt: AltUnit | None = None
    abbreviation: str | None = None


LABS: tuple[Measure, ...] = (
    Measure("Haemoglobin", "g/L", 90, 170, 0, 120, 155, "120 - 155"),
    Measure("White cell count", "x10^9/L", 20, 180, 1, 4.0, 11.0, "4.0 - 11.0", abbreviation="WBC"),
    Measure(
        "Creatinine",
        "umol/L",
        40,
        220,
        0,
        45,
        90,
        "45 - 90",
        AltUnit("mg/dL", 1 / 88.4, 2, "0.51", "1.02"),
    ),
    Measure(
        "Glucose (random)",
        "mmol/L",
        30,
        160,
        1,
        3.9,
        7.8,
        "3.9 - 7.8",
        AltUnit("mg/dL", 18.016, 0, "70", "140"),
    ),
    Measure("Sodium", "mmol/L", 128, 148, 0, 135, 145, "135 - 145"),
    Measure("Potassium", "mmol/L", 30, 60, 1, 3.5, 5.0, "3.5 - 5.0"),
    Measure("C-reactive protein", "mg/L", 1, 180, 0, None, 5, "< 5", abbreviation="CRP"),
    Measure("Haemoglobin A1c", "%", 45, 110, 1, 4.0, 6.0, "4.0 - 6.0", abbreviation="HbA1c"),
    Measure("Ferritin", "ug/L", 5, 400, 0, 30, 300, "30 - 300"),
)


@dataclass(frozen=True)
class Vital:
    name: str
    unit: str
    low: int
    high: int
    decimals: int
    alt: AltUnit | None = None


VITALS: tuple[Vital, ...] = (
    Vital("Heart rate", "bpm", 52, 118, 0),
    Vital("Body temperature", "C", 360, 395, 1),
    Vital("Body weight", "kg", 480, 1300, 1, AltUnit("lb", 2.20462, 0, None, None)),
)

# --- medicines ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Drug:
    name: str
    doses: tuple[str, ...]
    route: str
    frequencies: tuple[str, ...]


DRUGS: tuple[Drug, ...] = (
    Drug("Metformin", ("500 mg", "1000 mg"), "oral", ("twice daily", "with meals")),
    Drug("Aspirin", ("75 mg", "100 mg"), "oral", ("once daily",)),
    Drug("Atorvastatin", ("20 mg", "40 mg"), "oral", ("at night",)),
    Drug("Ramipril", ("2.5 mg", "5 mg", "10 mg"), "oral", ("once daily",)),
    Drug("Warfarin", ("3 mg", "5 mg"), "oral", ("once daily",)),
    Drug("Paracetamol", ("500 mg", "1 g"), "oral", ("as needed",)),
    Drug("Insulin glargine", ("10 units", "20 units"), "subcutaneous", ("at night",)),
    Drug("Amoxicillin-clavulanate", ("625 mg",), "oral", ("three times daily",)),
)

# How a medication line says what is being done with the medicine. Each phrase contains the words
# the status is read from, which are also the words an answer must give back as `status_words`.
# A phrase with `{when}` carries the medicine's time; one without it states none.
TAKING_PHRASES = ("continues", "started on {when}", "resumed on {when}")
STOPPED_PHRASES = ("stopped on {when}", "held on {when}", "discontinued on {when}")
PLANNED_PHRASES = ("to be started",)

# --- procedures and events -------------------------------------------------------------------


@dataclass(frozen=True)
class ProcedureTerm:
    article: str  # "a" or "an", as it is said
    name: str


PROCEDURES: tuple[ProcedureTerm, ...] = (
    ProcedureTerm("a", "chest X-ray"),
    ProcedureTerm("a", "colonoscopy"),
    ProcedureTerm("an", "appendectomy"),
    ProcedureTerm("an", "echocardiogram"),
    ProcedureTerm("a", "knee arthroscopy"),
    ProcedureTerm("a", "CT of the abdomen"),
    ProcedureTerm("an", "MRI of the lumbar spine"),
    ProcedureTerm("a", "cataract surgery"),
)

# The words an event is stated in. The first is a start, the second the end of the same stay.
ADMISSION_WORDS = "Admitted"
DISCHARGE_WORDS = "Discharged"
VISIT_WORDS = "Seen in clinic"

# --- people and places -------------------------------------------------------------------------

SEXES: tuple[str, ...] = ("female", "male", "other", "unknown")
FACILITIES: tuple[str, ...] = (
    "Example General Hospital",
    "Riverside Example Clinic",
    "Lakeside Example Practice",
    "Hillview Example Centre",
)

SYNTHETIC_LINE = (
    "SYNTHETIC DOCUMENT. Generated test data for software testing; not a medical record."
)
