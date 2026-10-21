"""Converting a stated number to the canonical unit of its dimension. Deterministic and exact.

AI-ARCHITECTURE 7: unit and value normalization is deterministic code with tests, never model
arithmetic. The table below lists UCUM units that differ from the canonical unit of their dimension
only by a fixed factor, so a conversion is one exact decimal multiplication. It converts **within a
dimension** and nowhere else:

* A mass concentration (`mg/dL`) is **not** converted to an amount concentration (`mmol/L`). That
  needs the molar mass of the substance measured, which is knowledge about the substance and not
  about the unit; nothing here has it, and a guess would be a wrong number that looks right.
* A unit with an offset (a temperature) or no fixed factor (an enzyme activity, a percentage, a
  pressure with one listed unit) has no entry: it is mapped to its concept and left as stated.

A converted value is computed when it is read and is never stored (DATA-MODEL 3.6, rule 6). It is
only as good as the unit mapping behind it, which a person has or has not verified.
`UNIT_TABLE_VERSION` changes whenever an entry does.
"""

from decimal import Decimal, DecimalException, Inexact, localcontext

from medatlas.terminology.type.terminology import NormalizedQuantity

UNIT_TABLE_VERSION = "1"
# The table is keyed by UCUM codes, so it applies only to concepts of the system with this code.
UCUM_SYSTEM_CODE = "ucum"

# UCUM code -> (dimension, canonical unit of the dimension, factor). A number in the unit, times the
# factor, is the same quantity in the canonical unit. Each factor is exact: it follows from the
# definitions of the prefixes and of the litre (and, for an inch, a foot, and a pound, from their
# international definitions in metres and grams).
_TABLE: dict[str, tuple[str, str, str]] = {
    # Mass concentration, canonical g/L.
    "g/L": ("mass_concentration", "g/L", "1"),
    "mg/L": ("mass_concentration", "g/L", "0.001"),
    "ug/L": ("mass_concentration", "g/L", "0.000001"),
    "g/dL": ("mass_concentration", "g/L", "10"),
    "mg/dL": ("mass_concentration", "g/L", "0.01"),
    "ug/dL": ("mass_concentration", "g/L", "0.00001"),
    "ng/dL": ("mass_concentration", "g/L", "0.00000001"),
    "mg/mL": ("mass_concentration", "g/L", "1"),
    "ug/mL": ("mass_concentration", "g/L", "0.001"),
    "ng/mL": ("mass_concentration", "g/L", "0.000001"),
    "pg/mL": ("mass_concentration", "g/L", "0.000000001"),
    # Amount concentration, canonical mol/L.
    "mol/L": ("amount_concentration", "mol/L", "1"),
    "mmol/L": ("amount_concentration", "mol/L", "0.001"),
    "umol/L": ("amount_concentration", "mol/L", "0.000001"),
    "nmol/L": ("amount_concentration", "mol/L", "0.000000001"),
    "pmol/L": ("amount_concentration", "mol/L", "0.000000000001"),
    # Cells per volume, canonical 10*9/L.
    "10*9/L": ("count_concentration", "10*9/L", "1"),
    "10*3/uL": ("count_concentration", "10*9/L", "1"),
    "10*6/uL": ("count_concentration", "10*9/L", "1000"),
    "10*12/L": ("count_concentration", "10*9/L", "1000"),
    "/uL": ("count_concentration", "10*9/L", "0.001"),
    "/mm3": ("count_concentration", "10*9/L", "0.001"),
    # Mass, canonical g.
    "kg": ("mass", "g", "1000"),
    "g": ("mass", "g", "1"),
    "mg": ("mass", "g", "0.001"),
    "ug": ("mass", "g", "0.000001"),
    "[lb_av]": ("mass", "g", "453.59237"),
    # Length, canonical m.
    "m": ("length", "m", "1"),
    "cm": ("length", "m", "0.01"),
    "mm": ("length", "m", "0.001"),
    "[in_i]": ("length", "m", "0.0254"),
    "[ft_i]": ("length", "m", "0.3048"),
    # Volume, canonical L.
    "L": ("volume", "L", "1"),
    "dL": ("volume", "L", "0.1"),
    "mL": ("volume", "L", "0.001"),
    "uL": ("volume", "L", "0.000001"),
}

# Units a terminology file may list that are deliberately **not** convertible here, with the reason.
# A unit that is in neither this table nor this set fails `tests/unit/test_unit_conversion.py`, so
# adding a unit to a file means deciding what it can do.
NOT_CONVERTED: dict[str, str] = {
    "%": "a fraction with no other unit in the table",
    "mm[Hg]": "the only pressure unit in the table",
    "Cel": "a temperature scale with an offset, not a factor",
    "[degF]": "a temperature scale with an offset, not a factor",
    "/min": "a rate with no other unit in the table",
    "U/L": "an enzyme activity: the unit of activity differs between methods",
    "[IU]/L": "an arbitrary unit defined per substance",
    "meq/L": "needs the valence of the substance",
    "mmol/mol": "a ratio of amounts of two substances (a test result unit)",
    "mL/min/{1.73_m2}": "a rate per body surface area, with no other unit in the table",
    "mosm/kg": "an osmolality with no other unit in the table",
    "s": "a time with no other unit in the table",
    "min": "a time with no other unit in the table",
    "h": "a time with no other unit in the table",
    "d": "a time with no other unit in the table",
    "kPa": "a pressure whose factor to mm[Hg] is not exact",
}


def known_units() -> frozenset[str]:
    """Every UCUM code the table converts."""
    return frozenset(_TABLE)


def canonical_unit(code: str) -> str | None:
    """The canonical unit of a unit's dimension, or None if the table does not convert it."""
    entry = _TABLE.get(code)
    return entry[1] if entry else None


def to_canonical(code: str, value: Decimal) -> NormalizedQuantity | None:
    """`value` in the unit `code`, expressed in the canonical unit of its dimension.

    None if the unit is not in the table, is already the canonical unit (nothing to show), or the
    product cannot be written exactly (never rounded).
    """
    entry = _TABLE.get(code)
    if entry is None or entry[1] == code:
        return None
    factor = Decimal(entry[2])
    try:
        with localcontext() as context:
            context.prec = 200
            context.traps[Inexact] = True
            # Normalizing drops trailing zeros and, like every operation, rounds to the context's
            # precision, so it is done here, where an inexact result raises.
            converted = (value * factor).normalize()
    except DecimalException:
        return None
    return NormalizedQuantity(
        value=format(converted, "f"),
        unit=entry[1],
        source_value=format(value, "f"),
        source_unit=code,
    )
