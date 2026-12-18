"""Local, deterministic answer grading (Phase 0 baseline).

NSMQ answers are mostly short factual strings or numbers, so most marking
needs no model call. This module only ACCEPTS clearly equivalent answers:

* case, surrounding whitespace/quotes/punctuation and leading articles
* numerically equal numbers (``4.0`` == ``4``, ``1,000`` == ``1000``,
  ``1/2`` == ``0.5``) within a configurable relative tolerance
* a known unit may be omitted or repeated, but a different unit is wrong
* lists in any order (``3 and 2`` == ``2, 3``)
* alternative accepted answers (for example the dedup ``answer_variants``)
* chemical symbols, formulae and ions are marked CASE-SENSITIVELY (``Co`` is
  cobalt, ``CO`` is carbon monoxide), while tolerating whitespace, a trailing
  full stop and unicode sub/superscripts (``H₂O`` == ``H2O``)

It never guesses: anything it cannot show to be equivalent is wrong.
Fuzzy and model-assisted grading are later phases.
"""

import math
import re
import unicodedata

DEFAULT_TOLERANCE = 1e-6

_NUMBER = r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:e[-+]?\d+)?"

_NUMERIC_ANSWER = re.compile(
    rf"^(?P<number>{_NUMBER})"
    r"(?:\s*/\s*(?P<denominator>\d+(?:\.\d+)?))?"
    r"\s*(?P<unit>.*)$"
)

_LIST_SEPARATOR = re.compile(r"\s*;\s*|,\s+|\s+and\s+|\s*&\s*")

_EDGE_QUOTES = "\"'`“”‘’"
_EDGE_PUNCTUATION = ".,;:!?"

# Units that may be left out (or added) without changing the answer.
KNOWN_UNITS = frozenset({
    "m", "cm", "mm", "km", "kg", "g", "mg", "s", "ms", "min", "h", "hr",
    "n", "kn", "j", "kj", "w", "kw", "pa", "kpa", "hz", "khz", "v", "mv",
    "a", "ma", "c", "k", "mol", "l", "ml", "dm3", "cm3", "m3", "m2", "cm2",
    "%", "°", "°c", "°f", "ohm", "ω", "ev", "kev", "mev", "rad", "deg",
    "m/s", "m/s2", "m/s^2", "ms-1", "ms^-1", "j/mol", "kj/mol", "g/mol",
    "g/cm3", "kg/m3", "n/m", "n/m2", "mol/dm3", "mol/l",
})


def normalize_answer(text):
    """Canonical form used for comparison (lower-case, tidy, no articles)."""

    if text is None:
        return ""

    text = unicodedata.normalize("NFKC", str(text)).lower()

    for dash in ("−", "–", "—"):
        text = text.replace(dash, "-")

    text = re.sub(r"\s+", " ", text).strip()

    previous = None

    while previous != text:
        previous = text
        text = text.strip(_EDGE_QUOTES).rstrip(_EDGE_PUNCTUATION).strip()

    return re.sub(r"^(?:the|a|an)\s+", "", text)


def _parse_numeric(text):
    match = _NUMERIC_ANSWER.match(text)

    if not match:
        return None

    value = float(match.group("number").replace(",", ""))

    denominator = match.group("denominator")

    if denominator is not None:
        denominator = float(denominator)

        if denominator == 0:
            return None

        value /= denominator

    unit = re.sub(r"[\s.]", "", match.group("unit"))

    return value, unit


def _units_compatible(student_unit, expected_unit):
    if student_unit == expected_unit:
        return True

    if not student_unit and expected_unit in KNOWN_UNITS:
        return True

    if not expected_unit and student_unit in KNOWN_UNITS:
        return True

    return False


def _single_match(student, expected, tolerance):
    if student == expected:
        return True

    student_number = _parse_numeric(student)
    expected_number = _parse_numeric(expected)

    if student_number is None or expected_number is None:
        return False

    (student_value, student_unit) = student_number
    (expected_value, expected_unit) = expected_number

    return math.isclose(
        student_value,
        expected_value,
        rel_tol=tolerance,
        abs_tol=1e-12,
    ) and _units_compatible(student_unit, expected_unit)


def _parts(text):
    return [part for part in _LIST_SEPARATOR.split(text) if part]


def _matches(student, expected, tolerance):
    if _single_match(student, expected, tolerance):
        return True

    student_parts = _parts(student)
    expected_parts = _parts(expected)

    if len(student_parts) < 2 or len(student_parts) != len(expected_parts):
        return False

    remaining = list(expected_parts)

    for part in student_parts:
        for index, candidate in enumerate(remaining):
            if _single_match(part, candidate, tolerance):
                del remaining[index]
                break
        else:
            return False

    return True


ELEMENT_SYMBOLS = frozenset(
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co "
    "Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb "
    "Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re "
    "Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es "
    "Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og".split()
)

# Ordinary words that are also element symbols: never treated as chemistry.
SYMBOL_WORDS = frozenset(
    {"be", "as", "at", "in", "no", "he", "am", "re", "pa", "ho"}
)

_ROMAN_NUMERAL = re.compile(r"^[IVX]+$")
_CHARGE = re.compile(r"\d*[+-]$")


def _chemical_text(text):
    """Comparison form for chemistry: case is kept, layout is ignored."""

    if text is None:
        return ""

    text = unicodedata.normalize("NFKC", str(text))
    text = text.replace("\u2212", "-").replace("\u00b7", ".")
    text = re.sub(r"[\s^]+", "", text)

    previous = None

    while previous != text:
        previous = text
        text = text.strip(_EDGE_QUOTES).rstrip(_EDGE_PUNCTUATION)

    return text


def _consume_group(text, index):
    """Consume element symbols, subscripts and brackets; return the new index
    or None if ``text`` is not a chemical formula at this position."""

    count = 0

    while index < len(text):
        character = text[index]

        if character.isupper():
            two = text[index:index + 2]

            if len(two) == 2 and two[1].islower() and two in ELEMENT_SYMBOLS:
                index += 2
            elif character in ELEMENT_SYMBOLS:
                index += 1
            else:
                return None

            count += 1

        elif character == "(":
            end = _consume_group(text, index + 1)

            if end is None or end >= len(text) or text[end] != ")":
                return None

            index = end + 1
            count += 1

        else:
            break

        while index < len(text) and text[index].isdigit():
            index += 1

    return index if count else None


def is_chemical(text):
    """True if ``text`` is a chemical symbol, formula or ion made only of real
    element symbols, e.g. ``Co``, ``NaCl``, ``H2O``, ``SO4 2-``, ``Fe3+``."""

    cleaned = _chemical_text(text)

    if not cleaned or cleaned.lower() in SYMBOL_WORDS:
        return False

    if _ROMAN_NUMERAL.match(cleaned):
        return False

    body = _CHARGE.sub("", cleaned)

    index = 0

    while True:
        index = _consume_group(body, index)

        if index is None:
            return False

        if index == len(body):
            return True

        if body[index] != ".":
            return False

        index += 1

        while index < len(body) and body[index].isdigit():
            index += 1


def _variant_text(variant):
    if isinstance(variant, dict):
        return variant.get("answer")

    return variant


def is_correct(
    student_answer,
    expected_answer,
    variants=(),
    tolerance=DEFAULT_TOLERANCE,
    case_sensitive_formulae=True,
):
    """True if ``student_answer`` equals the expected answer (or any accepted
    variant) after normalisation. Blank answers are never correct.

    ``case_sensitive_formulae`` marks expected chemical symbols/formulae with
    their case (``Co`` != ``CO``). Turn it off outside chemistry, where an
    answer such as ``CNS`` or ``ATP`` is an ordinary abbreviation.
    """

    student = normalize_answer(student_answer)

    if not student:
        return False

    candidates = [expected_answer, *(_variant_text(v) for v in variants or ())]

    for candidate in candidates:
        if case_sensitive_formulae and is_chemical(candidate):
            if _chemical_text(student_answer) == _chemical_text(candidate):
                return True

            continue

        expected = normalize_answer(candidate)

        if expected and _matches(student, expected, tolerance):
            return True

    return False
