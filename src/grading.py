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
from dataclasses import dataclass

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


# =====================================================================
# Tiered grading: free tiers first, a cheap model only for real ambiguity
# =====================================================================
#
#   1. normalised   case, punctuation, numbers, units, lists, formulae (above)
#   2. spelling / plural / fuzzy   free and local
#   3. llm          a small model, ONLY for ambiguous text answers, cached
#
# Anything the free tiers cannot decide and the judge is not asked about is
# simply incorrect: the grader never guesses in the student's favour.

FUZZY_MIN_LENGTH = 7          # shorter words are never fuzzy-matched
MAX_JUDGED_CHARS = 400        # longer answers are not sent to the judge
MIN_SHARED_PREFIX = 7         # two single words reach the judge only if they share this long a start

# British/American and other equivalent spellings, mapped to one canonical form.
_SPELLING_GROUPS = [
    ("sulphate", "sulfate"), ("sulphite", "sulfite"), ("sulphide", "sulfide"),
    ("sulphur", "sulfur"), ("sulphuric", "sulfuric"), ("aluminium", "aluminum"),
    ("haemoglobin", "hemoglobin"), ("oesophagus", "esophagus"), ("oestrogen", "estrogen"),
    ("anaemia", "anemia"), ("leukaemia", "leukemia"), ("haemophilia", "hemophilia"),
    ("diarrhoea", "diarrhea"), ("foetus", "fetus"), ("anaesthetic", "anesthetic"),
    ("colour", "color"), ("litre", "liter"), ("metre", "meter"), ("centre", "center"),
    ("fibre", "fiber"), ("grey", "gray"), ("programme", "program"),
    ("catalyse", "catalyze"), ("analyse", "analyze"), ("oxidise", "oxidize"),
    ("ionise", "ionize"), ("neutralise", "neutralize"), ("crystallise", "crystallize"),
    ("polymerise", "polymerize"), ("ionisation", "ionization"),
    ("crystallisation", "crystallization"), ("polymerisation", "polymerization"),
    ("neutralisation", "neutralization"),
]

_CANONICAL_SPELLING = {
    variant: group[0] for group in _SPELLING_GROUPS for variant in group
}


@dataclass
class Grade:
    verdict: str            # "correct" | "incorrect" | "uncertain"
    method: str             # which tier decided
    reason: str = ""
    cost_usd: float = 0.0
    cached: bool = False


def _is_words(text):
    return bool(text) and any(c.isalpha() for c in text) and all(
        c.isalpha() or c in " '-" for c in text
    )


def _canonical_tokens(text):
    return [_CANONICAL_SPELLING.get(token, token) for token in text.split()]


def _distance(a, b, limit):
    """Optimal-string-alignment edit distance; stops early past ``limit``."""

    if abs(len(a) - len(b)) > limit:
        return limit + 1

    rows = [list(range(len(b) + 1))]

    for i in range(1, len(a) + 1):
        row = [i] + [0] * len(b)

        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1

            row[j] = min(rows[-1][j] + 1, row[j - 1] + 1, rows[-1][j - 1] + cost)

            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                row[j] = min(row[j], rows[-2][j - 2] + 1)

        rows.append(row)

        if min(row) > limit:
            return limit + 1

    return rows[-1][-1]


def _is_plural_of(a, b):
    short, long_ = sorted((a, b), key=len)

    return len(short) >= 3 and long_ in (short + "s", short + "es")


def _is_typo_of(a, b):
    """One slip in the STEM of a long word (two for very long words). A slip in
    the last three letters is not forgiven: that is where related terms differ
    (nitrate/nitrite, ethanol/ethanal), so a person or the judge must decide."""

    if min(len(a), len(b)) < FUZZY_MIN_LENGTH or a[0] != b[0]:
        return False

    limit = 2 if max(len(a), len(b)) >= 12 else 1

    return _distance(a, b, limit) <= limit and a[-3:] == b[-3:]


def _free_match(student, candidate):
    """Compare two word-answers. Returns the method name or None."""

    if student.split() != candidate.split() and _canonical_tokens(student) == _canonical_tokens(candidate):
        return "spelling"

    ours, theirs = _canonical_tokens(student), _canonical_tokens(candidate)

    if len(ours) != len(theirs):
        return None

    differing = [(x, y) for x, y in zip(ours, theirs) if x != y]

    if len(differing) != 1:
        return None

    x, y = differing[0]

    if _is_plural_of(x, y):
        return "plural"

    if _is_typo_of(x, y):
        return "fuzzy"

    return None


def _stems(text):
    from src.analysis.topic_classifier import STOPWORDS

    return {
        token[:5]
        for token in re.findall(r"[a-z0-9]+", text.lower())
        if len(token) > 1 and token not in STOPWORDS
    }


def _shared_prefix(a, b):
    length = 0

    for x, y in zip(a, b):
        if x != y:
            break

        length += 1

    return length


def _worth_asking_the_judge(student, candidate):
    """Is this a plausible answer that needs a person's judgement? Clearly
    different answers are not sent: they are simply incorrect, for free."""

    if len(student) > MAX_JUDGED_CHARS:
        return False

    if len(student.split()) == 1 and len(candidate.split()) == 1:
        return _shared_prefix(student, candidate) >= MIN_SHARED_PREFIX

    wanted = _stems(candidate)
    shared = wanted & _stems(student)

    return bool(wanted) and (len(shared) >= 2 or len(shared) / len(wanted) >= 0.5)


def grade_answer(
    student_answer,
    expected_answer,
    variants=(),
    *,
    question=None,
    case_sensitive_formulae=True,
    judge=None,
    tolerance=DEFAULT_TOLERANCE,
):
    """Grade one answer through the tiers. Returns a ``Grade``."""

    student = normalize_answer(student_answer)

    if not student:
        return Grade("incorrect", "blank")

    if is_correct(
        student_answer, expected_answer, variants,
        tolerance=tolerance, case_sensitive_formulae=case_sensitive_formulae,
    ):
        return Grade("correct", "normalised")

    candidates = [expected_answer, *(_variant_text(v) for v in variants or ())]
    candidates = [c for c in candidates if normalize_answer(c)]

    # Numbers and chemical formulae are exact: never fuzzy-matched or judged.
    word_candidates = [
        c for c in candidates
        if _is_words(normalize_answer(c)) and not is_chemical(c)
    ]

    if not word_candidates:
        return Grade("incorrect", "numeric_or_formula")

    # Tier 2: free spelling / plural / typo tolerance.
    if _is_words(student):
        for candidate in word_candidates:
            method = _free_match(student, normalize_answer(candidate))

            if method:
                return Grade("correct", method)

    # Tier 3: the judge, only for answers that plausibly say the same thing.
    asked = any(
        _worth_asking_the_judge(student, normalize_answer(c)) for c in word_candidates
    )

    if not asked or judge is None:
        return Grade("incorrect", "no_match")

    alternatives = [c for c in candidates if c is not expected_answer]

    verdict = judge.judge(question or "", expected_answer, student_answer, alternatives)

    if verdict.correct is None:
        return Grade("uncertain", "llm_unavailable", reason=verdict.error or "")

    return Grade(
        "correct" if verdict.correct else "incorrect",
        "llm",
        reason=verdict.reason,
        cost_usd=verdict.cost_usd,
        cached=verdict.cached,
    )
