import pytest

from src.grading import is_correct, normalize_answer


# ------------------------------------------------------------- normalisation

@pytest.mark.parametrize(
    "raw, expected",
    [
        ("  Paris  ", "paris"),
        ("PARIS.", "paris"),
        ("\"Paris\"", "paris"),
        ("Paris!", "paris"),
        ("the mitochondria", "mitochondria"),
        ("A concave lens", "concave lens"),
        ("An electron", "electron"),
        ("Newton's   first\tlaw", "newton's first law"),
        ("−3", "-3"),
        ("café", "café"),
    ],
)
def test_normalize_answer(raw, expected):
    assert normalize_answer(raw) == expected


def test_normalize_answer_handles_none_and_non_strings():
    assert normalize_answer(None) == ""
    assert normalize_answer(42) == "42"


# ------------------------------------------------------------ plain text

@pytest.mark.parametrize(
    "student, expected",
    [
        ("Paris", "Paris"),
        ("  paris ", "Paris"),
        ("Paris.", "Paris"),
        ("the Mitochondrion", "Mitochondrion"),
        ("Concave   Lens", "concave lens"),
    ],
)
def test_equivalent_text_answers_are_correct(student, expected):
    assert is_correct(student, expected)


@pytest.mark.parametrize(
    "student, expected",
    [
        ("London", "Paris"),
        ("Paris Hilton", "Paris"),
        ("", "Paris"),
        ("   ", "Paris"),
        (None, "Paris"),
    ],
)
def test_different_or_empty_answers_are_wrong(student, expected):
    assert not is_correct(student, expected)


def test_empty_expected_answer_is_never_correct():
    assert not is_correct("", "")
    assert not is_correct("anything", "")
    assert not is_correct("anything", None)


# ----------------------------------------------------------------- numbers

@pytest.mark.parametrize(
    "student, expected",
    [
        ("4.0", "4"),
        ("4", "4.00"),
        ("1,000", "1000"),
        ("−3", "-3"),
        ("0.5", "1/2"),
        ("1/2", "0.5"),
        ("2e3", "2000"),
        ("+7", "7"),
    ],
)
def test_numerically_equal_answers_are_correct(student, expected):
    assert is_correct(student, expected)


@pytest.mark.parametrize(
    "student, expected",
    [
        ("5", "4"),
        ("3.14", "3.14159"),
        ("0.33", "1/3"),
        ("-4", "4"),
    ],
)
def test_numerically_different_answers_are_wrong(student, expected):
    assert not is_correct(student, expected)


def test_numeric_tolerance_is_configurable():
    assert not is_correct("3.14", "3.14159")
    assert is_correct("3.14", "3.14159", tolerance=1e-3)


# ------------------------------------------------------------------- units

@pytest.mark.parametrize(
    "student, expected",
    [
        ("10 m/s", "10 m/s"),
        ("10m/s", "10 m/s"),
        ("10.0 M/S", "10 m/s"),
        ("10", "10 m/s"),          # forgetting a known unit is accepted
        ("10 m/s", "10"),
        ("5 N", "5"),
        ("100 °C", "100"),
        ("50%", "50"),
    ],
)
def test_known_units_are_matched_or_may_be_omitted(student, expected):
    assert is_correct(student, expected)


@pytest.mark.parametrize(
    "student, expected",
    [
        ("10 km/s", "10 m/s"),
        ("10 kg", "10 m"),
        ("5 N", "5 J"),
    ],
)
def test_different_known_units_are_wrong(student, expected):
    assert not is_correct(student, expected)


def test_unknown_trailing_text_is_not_treated_as_a_unit():
    # "2x" is an algebraic answer, not "2" with a unit.
    assert is_correct("2x", "2x")
    assert not is_correct("2", "2x")
    assert not is_correct("2x", "2")


# -------------------------------------------------------------- list answers

@pytest.mark.parametrize(
    "student, expected",
    [
        ("2 and 3", "2 and 3"),
        ("3 and 2", "2 and 3"),
        ("2, 3", "2 and 3"),
        ("2;3", "2 and 3"),
        ("Sodium and Chlorine", "chlorine, sodium"),
    ],
)
def test_list_answers_match_regardless_of_order_and_separator(student, expected):
    assert is_correct(student, expected)


@pytest.mark.parametrize(
    "student, expected",
    [
        ("2", "2 and 3"),
        ("2 and 4", "2 and 3"),
        ("2 and 3 and 4", "2 and 3"),
    ],
)
def test_incomplete_or_wrong_lists_are_wrong(student, expected):
    assert not is_correct(student, expected)


def test_a_thousands_separator_is_not_a_list_separator():
    assert is_correct("1,000", "1000")
    assert not is_correct("1,000", "1 and 000")


# ----------------------------------------------------------------- variants

def test_alternative_answers_are_accepted():
    assert is_correct("Mitochondrion", "Mitochondria", variants=["mitochondrion"])


def test_variants_may_be_dedup_answer_variant_records():
    variants = [{"answer": "newton", "count": 2}, {"answer": "N", "count": 1}]

    assert is_correct("Newton", "N/A", variants=variants)
    assert not is_correct("Joule", "N/A", variants=variants)


# ------------------------------------------------- chemical symbols/formulae
# Regression: case-folding used to make cobalt (Co) equal carbon monoxide (CO).

@pytest.mark.parametrize(
    "student, expected",
    [
        ("Co", "Co"),
        ("NaCl", "NaCl"),
        ("H2O", "H2O"),
        ("H₂O", "H2O"),              # unicode subscripts
        ("H 2 O", "H2O"),            # stray whitespace
        ("NaCl.", "NaCl"),           # trailing punctuation
        ("SO4^2-", "SO4 2-"),
        ("SO₄²⁻", "SO4 2-"),
        ("Fe³⁺", "Fe3+"),
        ("Cl-", "Cl−"),              # unicode minus
        ("CuSO4·5H2O", "CuSO4.5H2O"),
        ("Ca(OH)2", "Ca(OH)2"),
    ],
)
def test_chemical_answers_match_with_the_right_case(student, expected):
    assert is_correct(student, expected)


@pytest.mark.parametrize(
    "student, expected",
    [
        ("co", "Co"),                 # cobalt, not carbon monoxide
        ("CO", "Co"),
        ("Co", "CO"),
        ("nacl", "NaCl"),
        ("Nacl", "NaCl"),
        ("h2o", "H2O"),
        ("so4 2-", "SO4 2-"),
        ("fe3+", "Fe3+"),
        ("cuso4.5h2o", "CuSO4.5H2O"),
        ("CU", "Cu"),
    ],
)
def test_chemical_answers_with_the_wrong_case_are_wrong(student, expected):
    assert not is_correct(student, expected)


def test_accepted_variants_follow_their_own_kind():
    variants = ["NaCl"]

    assert is_correct("NaCl", "Sodium chloride", variants=variants)
    assert not is_correct("nacl", "Sodium chloride", variants=variants)
    assert is_correct("sodium chloride", "Sodium chloride", variants=variants)


@pytest.mark.parametrize(
    "student, expected",
    [
        ("newton", "Newton"),
        ("gold", "Gold"),
        ("sodium", "Sodium"),
        ("cat", "Cat"),
        ("bone", "Bone"),
        ("a", "A"),
        ("4.0", "4"),
        ("no", "No"),               # a plain word that is also a symbol
        ("he", "He"),
        ("as", "As"),
        ("ii", "II"),               # Roman numerals are not formulae
        ("iv", "IV"),
    ],
)
def test_ordinary_words_and_numbers_stay_case_insensitive(student, expected):
    assert is_correct(student, expected)


def test_non_chemistry_subjects_can_turn_formula_case_sensitivity_off():
    # Biology answers such as CNS or ATP are not formulae.
    assert not is_correct("cns", "CNS")
    assert is_correct("cns", "CNS", case_sensitive_formulae=False)
    assert is_correct("atp", "ATP")
