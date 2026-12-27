"""Tiered grading: free tiers first, a cheap model only for real ambiguity."""

import csv
from pathlib import Path

import pytest

from src.grading import Grade, grade_answer
from src.llm.judge import JudgeVerdict

CASES = Path(__file__).resolve().parent.parent / "data" / "grading_eval" / "example_cases.csv"


def load_cases():
    with CASES.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


class RecordingJudge:
    """Returns the scripted verdict and remembers every question it was asked."""

    def __init__(self, correct=True, reason="stub", cost=0.0003, error=None):
        self.result = JudgeVerdict(correct=correct, reason=reason, cost_usd=cost, error=error)
        self.calls = []

    def judge(self, question, expected, student, variants=()):
        self.calls.append((question, expected, student, tuple(variants)))
        return self.result


class NeverJudge:
    def judge(self, *args, **kwargs):
        raise AssertionError(f"the judge must not be called for {args!r}")


def variants_of(row):
    return [v for v in row["variants"].split(";") if v]


# ---------------------------------------------------------- the case file

@pytest.mark.parametrize("row", [r for r in load_cases() if r["route"] in ("normalised", "spelling", "plural", "fuzzy")],
                         ids=lambda r: f"{r['expected']}|{r['student']}")
def test_free_tiers_accept_and_say_which_tier_did_it(row):
    grade = grade_answer(row["student"], row["expected"], variants_of(row), judge=NeverJudge())

    assert grade.verdict == "correct"
    assert grade.method == row["route"]
    assert grade.cost_usd == 0.0


@pytest.mark.parametrize("row", [r for r in load_cases() if r["route"] == "free_incorrect"],
                         ids=lambda r: f"{r['expected']}|{r['student']}")
def test_clearly_different_answers_are_rejected_without_asking_the_judge(row):
    grade = grade_answer(row["student"], row["expected"], variants_of(row), question=row["question"] or None,
                         judge=NeverJudge())

    assert grade.verdict == "incorrect"
    assert grade.cost_usd == 0.0


@pytest.mark.parametrize("row", [r for r in load_cases() if r["route"] == "judge"],
                         ids=lambda r: f"{r['expected'][:20]}|{r['student'][:20]}")
def test_only_genuinely_ambiguous_answers_reach_the_judge(row):
    judge = RecordingJudge(correct=(row["human"] == "y"), reason="because")

    grade = grade_answer(row["student"], row["expected"], variants_of(row),
                         question=row["question"] or None, judge=judge)

    assert len(judge.calls) == 1
    assert grade.method == "llm"
    assert grade.verdict == ("correct" if row["human"] == "y" else "incorrect")
    assert grade.reason == "because"
    assert grade.cost_usd == pytest.approx(0.0003)


def test_the_example_file_has_the_columns_the_evaluation_tool_documents():
    rows = load_cases()

    assert set(rows[0]) >= {"question", "expected", "variants", "student", "human", "route"}
    assert {r["human"] for r in rows} == {"y", "n"}
    assert len(rows) >= 50


# ------------------------------------------------ what never reaches the judge

@pytest.mark.parametrize(
    "student, expected",
    [
        ("", "Paris"),                      # blank
        ("   ", "Paris"),
        ("Paris", "Paris"),                 # already correct
        ("5", "4"),                         # numbers are exact
        ("co", "Co"),                       # chemical symbols are exact
        ("nacl", "NaCl"),
        ("London", "Paris"),                # nothing in common
    ],
)
def test_the_judge_is_never_called_for_these(student, expected):
    grade_answer(student, expected, judge=NeverJudge())


def test_a_very_long_answer_is_not_sent_to_the_judge():
    grade = grade_answer("force " * 200, "Newton's second law about force", judge=NeverJudge())

    assert grade.verdict == "incorrect"
    assert grade.method == "no_match"


def test_accepted_variants_are_checked_by_every_free_tier():
    variants = [{"answer": "sulphate", "count": 2}]

    assert grade_answer("sulfate", "SO4 2-", variants, judge=NeverJudge()).method == "spelling"


def test_variants_are_passed_to_the_judge_as_alternatives():
    judge = RecordingJudge()

    grade_answer("the process of photosynthesis", "Photosynthesis", ["making food from light"], judge=judge)

    assert judge.calls[0][3] == ("making food from light",)


# ------------------------------------------------- when the judge cannot help

def test_without_a_judge_an_ambiguous_answer_is_simply_incorrect():
    grade = grade_answer("the process of photosynthesis", "Photosynthesis")

    assert (grade.verdict, grade.method) == ("incorrect", "no_match")


def test_a_judge_that_cannot_decide_gives_uncertain_not_a_guess():
    judge = RecordingJudge(correct=None, error="Refused: this call would pass the 'grading_fallback' cap")

    grade = grade_answer("the process of photosynthesis", "Photosynthesis", judge=judge)

    assert (grade.verdict, grade.method) == ("uncertain", "llm_unavailable")
    assert "cap" in grade.reason
    assert grade.cost_usd == 0.0


def test_a_blank_answer_is_incorrect_with_its_own_method():
    grade = grade_answer("", "Paris")

    assert (grade.verdict, grade.method) == ("incorrect", "blank")


# ------------------------------------------------------------- fuzzy details

@pytest.mark.parametrize(
    "student, expected",
    [
        ("photosinthesis", "photosynthesis"),       # one stem typo, long word
        ("mitocondria", "mitochondria"),
        ("photosyntesis process", "photosynthesis process"),
    ],
)
def test_a_single_typo_inside_a_long_word_is_forgiven(student, expected):
    assert grade_answer(student, expected, judge=NeverJudge()).verdict == "correct"


@pytest.mark.parametrize(
    "student, expected",
    [
        ("nitrite", "nitrate"),
        ("sulphite", "sulphate"),
        ("hotosynthesis", "photosynthesis"),         # first letter missing
        ("cat", "car"),                              # short words are never fuzzy-matched
        ("alkane", "alkene"),
        ("proton", "protein"),
        ("ethanal", "ethanol"),
    ],
)
def test_near_miss_terms_are_rejected_for_free_without_troubling_the_judge(student, expected):
    grade = grade_answer(student, expected, judge=NeverJudge())

    assert grade.verdict == "incorrect"
    assert grade.cost_usd == 0.0


@pytest.mark.parametrize(
    "student, expected",
    [
        ("photosynthesiz", "photosynthesis"),                   # the ending changes: a typo or another term?
        ("photosyntesiss", "photosynthesis"),                   # two slips, one at the end
        ("photosinthesis cell", "photosynthesis nucleus"),      # one word matches, one does not
        ("mitochondria", "mitochondrion"),                      # a different word form
    ],
)
def test_doubtful_cases_are_not_forgiven_for_free_but_referred_to_the_judge(student, expected):
    judge = RecordingJudge(correct=False)

    grade = grade_answer(student, expected, judge=judge)

    assert len(judge.calls) == 1
    assert (grade.verdict, grade.method) == ("incorrect", "llm")
    assert grade_answer(student, expected).verdict == "incorrect", "and with no judge they simply fail"


def test_two_single_words_reach_the_judge_only_when_they_share_a_long_start():
    judge = RecordingJudge()

    grade_answer("chlorine", "chloride", judge=judge)                 # 'chlori' then different: a different term
    grade_answer("sulphite", "sulphate", judge=judge)
    assert judge.calls == []

    grade_answer("mitochondria", "mitochondrion", judge=judge)        # long shared start: maybe the same term
    assert len(judge.calls) == 1


def test_the_grade_is_a_plain_value_object():
    grade = grade_answer("Paris", "Paris")

    assert isinstance(grade, Grade)
    assert (grade.verdict, grade.method, grade.reason, grade.cost_usd) == ("correct", "normalised", "", 0.0)


# --------------------------------------- related but DIFFERENT terms stay different

RELATED_BUT_DIFFERENT = [
    ("lactose", "lactase"), ("amylase", "amylose"), ("sucrose", "sucrase"), ("maltose", "maltase"),
    ("cellulose", "cellulase"), ("calcium", "calcite"), ("glucose", "fructose"), ("ureter", "urethra"),
    ("stomata", "stomate"), ("diode", "triode"), ("mitosis", "mitoses"), ("hydroxide", "hydroxyde"),
    ("sulphuric", "sulphurous"), ("benzene", "benzine"), ("propanone", "propanoic"), ("ethene", "ethane"),
    ("butanol", "butanal"), ("chlorate", "chlorite"), ("manganate", "manganite"), ("arsenate", "arsenite"),
    ("fluorine", "fluoride"), ("bromine", "bromide"), ("iodine", "iodide"), ("carbonic", "carbonate"),
    ("ketone", "ketose"), ("anabolism", "catabolism"), ("hypothalamus", "hypothalamic"),
    ("thalamus", "hypothalamus"), ("prokaryote", "eukaryote"), ("autotroph", "heterotroph"),
    ("acceleration", "deceleration"), ("velocity", "velocities"), ("refraction", "reflection"),
    ("conduction", "convection"), ("kinetic", "potential"), ("series", "parallel"), ("inductor", "conductor"),
    ("isobar", "isotope"), ("alpha particle", "beta particle"), ("positive", "negative"), ("anion", "cation"),
    ("oxidising agent", "reducing agent"), ("strong acid", "weak acid"),
]


@pytest.mark.parametrize("expected, student", RELATED_BUT_DIFFERENT, ids=lambda v: str(v))
def test_free_tiers_never_forgive_a_related_but_different_term(expected, student):
    for answer, target in ((student, expected), (expected, student)):
        assert grade_answer(answer, target).verdict == "incorrect"


@pytest.mark.parametrize("student, expected", [("nitrogens", "nitrogen"), ("capacitors", "capacitor"), ("gamma rays", "gamma ray")])
def test_a_plain_plural_is_forgiven(student, expected):
    assert grade_answer(student, expected).method == "plural"
