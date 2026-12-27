import pytest

from src.analysis.topic_classifier import TfidfCentroidClassifier, cross_validate

TEXTS = [
    "force momentum velocity acceleration of a moving body",
    "newton force acting on a mass produces acceleration",
    "velocity and momentum of a colliding trolley",
    "lens focal length image formed by a concave lens",
    "mirror reflection image and focal length",
    "refraction of light through a convex lens",
] * 4
LABELS = ["mechanics"] * 3 + ["optics"] * 3
LABELS = LABELS * 4


def fitted(**kwargs):
    return TfidfCentroidClassifier(**kwargs).fit(TEXTS, LABELS)


def test_it_predicts_the_closest_topic():
    classifier = fitted()

    assert classifier.predict("a body gains momentum and velocity under a force")[0] == "mechanics"
    assert classifier.predict("an image is formed by the lens at its focal length")[0] == "optics"


def test_it_abstains_instead_of_guessing_when_nothing_matches():
    label, confidence, _ = fitted().predict("zebra giraffe savannah")

    assert label is None
    assert confidence == 0.0


def test_it_abstains_when_two_topics_are_equally_close():
    label, _, scores = fitted(min_margin=0.2).predict("force lens")

    assert label is None
    assert set(scores) == {"mechanics", "optics"}


def test_confidence_is_higher_for_a_clearer_question():
    classifier = fitted()

    clear = classifier.predict("force momentum velocity acceleration")[1]
    vague = classifier.predict("force and a lens")[1]

    assert clear > vague


def test_training_and_prediction_are_deterministic():
    first = fitted().predict("momentum of a body")
    second = fitted().predict("momentum of a body")

    assert first == second


def test_fitting_needs_at_least_two_topics():
    with pytest.raises(ValueError, match="two"):
        TfidfCentroidClassifier().fit(["a b", "c d"], ["only", "only"])


def test_texts_and_labels_must_line_up():
    with pytest.raises(ValueError, match="same length"):
        TfidfCentroidClassifier().fit(["a"], ["x", "y"])


def test_bigrams_help_distinguish_phrases():
    texts = ["standard deviation of the data"] * 5 + ["standard enthalpy of formation"] * 5
    labels = ["statistics"] * 5 + ["energetics"] * 5

    classifier = TfidfCentroidClassifier().fit(texts, labels)

    assert classifier.predict("find the standard deviation")[0] == "statistics"
    assert classifier.predict("the standard enthalpy change")[0] == "energetics"


# ----------------------------------------------------------- cross validation

def test_cross_validation_reports_accuracy_and_coverage():
    result = cross_validate(TEXTS, LABELS, folds=4, seed=1)

    assert result["examples"] == len(TEXTS)
    assert result["accuracy"] == 1.0
    assert result["coverage"] == 1.0
    assert result["accuracy_when_answered"] == 1.0
    assert result["folds"] == 4


def test_abstentions_count_against_accuracy_but_not_against_precision():
    # An impossible threshold forces abstention everywhere.
    result = cross_validate(TEXTS, LABELS, folds=4, seed=1, min_similarity=1.01)

    assert result["coverage"] == 0.0
    assert result["accuracy"] == 0.0
    assert result["accuracy_when_answered"] is None


def test_cross_validation_is_reproducible():
    assert cross_validate(TEXTS, LABELS, folds=3, seed=5) == cross_validate(TEXTS, LABELS, folds=3, seed=5)


# ------------------------------------------------------------------ stopwords

def test_filler_words_alone_never_decide_a_topic():
    # "an" occurs only in the optics sentences; it must not pull an unrelated
    # question towards optics.
    texts = ["force and momentum of the body"] * 5 + ["the lens forms an image of the object"] * 5
    labels = ["mechanics"] * 5 + ["optics"] * 5
    classifier = TfidfCentroidClassifier().fit(texts, labels)

    label, confidence, _ = classifier.predict("What happens to an apple when it is cooked?")

    assert label is None
    assert confidence == 0.0


def test_quiz_command_words_are_ignored_too():
    from src.analysis.topic_classifier import features

    assert features("State the law of momentum") == ["law", "momentum", "law_momentum"]
    assert features("Calculate the force. Find a, the acceleration!") == [
        "force", "acceleration", "force_acceleration",
    ]
