"""Converting a stated number to the canonical unit of its dimension (AI-ARCHITECTURE 7).

Exact decimal arithmetic, within a dimension only. A conversion that needs knowledge about the
substance measured (mass to amount) is deliberately not here, and a test says so.
"""

import json
import re
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest

from medatlas.terminology.service import loader, unit_conversion
from medatlas.terminology.service.unit_conversion import (
    NOT_CONVERTED,
    canonical_unit,
    known_units,
    to_canonical,
)


@pytest.mark.parametrize(
    ("code", "value", "expected_value", "expected_unit"),
    [
        ("mg/dL", "90", "0.9", "g/L"),
        ("mg/dL", "118.5", "1.185", "g/L"),
        ("g/dL", "11.8", "118", "g/L"),
        ("mg/L", "5", "0.005", "g/L"),
        ("ug/L", "250", "0.00025", "g/L"),
        ("ng/mL", "12", "0.000012", "g/L"),
        ("mmol/L", "5.4", "0.0054", "mol/L"),
        ("umol/L", "92", "0.000092", "mol/L"),
        ("10*3/uL", "6.2", "6.2", "10*9/L"),
        ("10*6/uL", "4.5", "4500", "10*9/L"),
        ("/uL", "7000", "7", "10*9/L"),
        ("kg", "72", "72000", "g"),
        ("[lb_av]", "180", "81646.6266", "g"),
        ("cm", "172", "1.72", "m"),
        ("[in_i]", "70", "1.778", "m"),
        ("mL", "250", "0.25", "L"),
    ],
)
def test_a_number_is_converted_exactly_within_its_dimension(
    code: str, value: str, expected_value: str, expected_unit: str
) -> None:
    quantity = to_canonical(code, Decimal(value))
    assert quantity is not None
    assert (quantity.value, quantity.unit) == (expected_value, expected_unit)


def test_a_value_that_is_already_in_the_canonical_unit_shows_nothing_new() -> None:
    assert to_canonical("g/L", Decimal("118")) is None
    assert to_canonical("mol/L", Decimal("1")) is None


def test_a_unit_outside_the_table_has_no_conversion() -> None:
    assert to_canonical("mm[Hg]", Decimal("118")) is None
    assert to_canonical("Cel", Decimal("37.2")) is None
    assert to_canonical("furlongs", Decimal("1")) is None


def test_mass_concentration_is_not_converted_to_amount_concentration() -> None:
    """mg/dL to mmol/L needs the molar mass of what was measured; the table has none."""
    mass = to_canonical("mg/dL", Decimal("90"))
    amount = to_canonical("mmol/L", Decimal("5"))
    assert mass is not None
    assert amount is not None
    assert mass.unit == "g/L"
    assert amount.unit == "mol/L"  # two dimensions, never joined
    assert canonical_unit("mg/dL") != canonical_unit("mmol/L")


def test_a_negative_and_a_long_number_stay_exact() -> None:
    negative = to_canonical("mg/dL", Decimal("-3"))
    assert negative is not None
    assert negative.value == "-0.03"
    long = to_canonical("mg/dL", Decimal("1." + "1" * 80))
    assert long is not None
    assert long.value == "0.01" + "1" * 80


def test_a_result_that_cannot_be_written_exactly_is_not_shown() -> None:
    assert to_canonical("mg/dL", Decimal("1." + "1" * 250)) is None


def test_every_dimension_has_its_canonical_unit_in_the_table_with_factor_one() -> None:
    for code in known_units():
        canonical = canonical_unit(code)
        assert canonical is not None
        assert canonical_unit(canonical) == canonical  # the canonical unit converts to itself


def test_the_table_and_the_not_converted_list_do_not_overlap() -> None:
    assert not known_units() & set(NOT_CONVERTED)


def test_every_unit_of_the_shipped_file_has_been_decided() -> None:
    """A unit added to the file must either convert or say why it does not."""
    definition = loader.read_terminology_file(loader.FIXTURES_DIR / "ucum-2.2-s1.json")
    codes = {entry.code for entry in definition.concepts}
    assert codes <= known_units() | set(NOT_CONVERTED), sorted(
        codes - known_units() - set(NOT_CONVERTED)
    )
    assert known_units() <= codes, sorted(known_units() - codes)


def test_the_factors_in_the_table_are_exact_decimals() -> None:
    table = json.loads(
        json.dumps({code: str(unit_conversion.canonical_unit(code)) for code in known_units()})
    )
    assert table  # the table is not empty
    for code in known_units():
        quantity = to_canonical(code, Decimal("1"))
        if quantity is not None:
            assert Decimal(quantity.value) > 0
    assert Path(loader.FIXTURES_DIR / "ucum-2.2-s1.json").exists()


def test_a_conversion_carries_what_it_was_computed_from() -> None:
    quantity = to_canonical("mg/dL", Decimal("90.0"))
    assert quantity is not None
    # The number as stated (trailing zero kept), the unit it was multiplied under, and the result.
    assert (quantity.source_value, quantity.source_unit) == ("90.0", "mg/dL")
    assert (quantity.value, quantity.unit) == ("0.9", "g/L")


# --- an independent check of every factor -------------------------------------------------------
#
# The table's factors are checked against a second derivation that does not read them: each unit
# code is taken apart into SI prefixes and atoms, each reduced to a magnitude and a dimension, and
# the factor must equal the ratio of the unit's magnitude to its canonical unit's, with the same
# dimension. So a unit that is in the table is not trusted for being there: a wrong factor, or a
# unit filed under a dimension it does not have, fails here. What this relies on is only the SI
# prefixes, the litre as a cubic decimetre, and the international inch, foot, and pound.

_PREFIX = {
    "k": Fraction(10) ** 3,
    "d": Fraction(1, 10),
    "c": Fraction(1, 100),
    "m": Fraction(1, 1000),
    "u": Fraction(1, 10**6),
    "n": Fraction(1, 10**9),
    "p": Fraction(1, 10**12),
}
# Dimension: exponents of (mass in g, length in m, amount in mol).
_Dim = tuple[int, int, int]
_ATOM: dict[str, tuple[Fraction, _Dim]] = {
    "g": (Fraction(1), (1, 0, 0)),
    "m": (Fraction(1), (0, 1, 0)),
    "mol": (Fraction(1), (0, 0, 1)),
    "L": (Fraction(1, 1000), (0, 3, 0)),  # a litre is a cubic decimetre: 10**-3 m**3
}
_NON_METRIC: dict[str, tuple[Fraction, _Dim]] = {
    "[lb_av]": (Fraction("453.59237"), (1, 0, 0)),  # avoirdupois pound, in grams
    "[in_i]": (Fraction("0.0254"), (0, 1, 0)),  # international inch, in metres
    "[ft_i]": (Fraction("0.0254") * 12, (0, 1, 0)),  # twelve inches
}


def _term(text: str) -> tuple[Fraction, _Dim]:
    """One term of a unit code: a power of ten, a non-metric atom, or prefix + atom + exponent."""
    power = re.fullmatch(r"10\*(\d+)", text)
    if power:
        return Fraction(10) ** int(power.group(1)), (0, 0, 0)
    if text in _NON_METRIC:
        return _NON_METRIC[text]
    match = re.fullmatch(r"([a-zA-Z]+?)(\d*)", text)
    assert match, text
    body, exponent = match.group(1), int(match.group(2) or "1")
    if body in _ATOM:
        scale, dim = _ATOM[body]
    else:
        assert body[0] in _PREFIX, text  # a prefix and an atom, or fail
        assert body[1:] in _ATOM, text
        scale, dim = _ATOM[body[1:]]
        scale = scale * _PREFIX[body[0]]
    return scale**exponent, (dim[0] * exponent, dim[1] * exponent, dim[2] * exponent)


def _magnitude(code: str) -> tuple[Fraction, _Dim]:
    """`numerator/denominator` (either may be empty for 1) as a magnitude and a dimension."""
    top, _, bottom = code.partition("/")
    assert "/" not in bottom, code  # one division only, as in every unit of the table
    scale, dim = _term(top) if top else (Fraction(1), (0, 0, 0))
    if bottom:
        divisor_scale, divisor_dim = _term(bottom)
        scale = scale / divisor_scale
        dim = (dim[0] - divisor_dim[0], dim[1] - divisor_dim[1], dim[2] - divisor_dim[2])
    return scale, dim


@pytest.mark.parametrize("code", sorted(known_units()))
def test_every_factor_equals_the_ratio_derived_from_prefixes_and_atoms(code: str) -> None:
    canonical = canonical_unit(code)
    assert canonical is not None
    magnitude, dimension = _magnitude(code)
    canonical_magnitude, canonical_dimension = _magnitude(canonical)
    assert dimension == canonical_dimension, f"{code} is not of the dimension of {canonical}"
    tabulated = unit_conversion._TABLE[code][2]
    assert Fraction(Decimal(tabulated)) == magnitude / canonical_magnitude, code


def test_the_derivation_itself_tells_the_dimensions_apart() -> None:
    """If the oracle could not see a difference, agreeing with it would prove nothing."""
    assert _magnitude("mg/dL")[1] != _magnitude("mmol/L")[1]  # mass vs amount per volume
    assert _magnitude("mg/dL")[1] != _magnitude("/uL")[1]  # mass vs count per volume
    assert _magnitude("kg")[1] != _magnitude("m")[1]
    assert _magnitude("mg/dL")[0] / _magnitude("g/L")[0] == Fraction(1, 100)
