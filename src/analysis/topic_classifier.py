"""A small, dependency-free topic classifier (TF-IDF, nearest centroid).

It learns from labelled questions (manual seeds and unambiguous keyword
matches) and is allowed to say "I don't know": it abstains when the question
shares nothing with any topic, or when two topics are about equally close.
Deterministic, offline, no model downloads. A sentence-embedding model can
replace it later if this baseline proves too weak (measure first).
"""

import math
import random
import re
from collections import Counter, defaultdict

_TOKEN = re.compile(r"[a-z0-9]+(?:['’\-][a-z0-9]+)*")


# Filler words and quiz command words say nothing about the TOPIC. Without this,
# a question can be pulled towards a topic just because it shares "an" or "is"
# with one of its training sentences.
STOPWORDS = frozenset("""
a an the of and or to in on at by for with from as is are was were be been being
it its this that these those what which who whom whose how when where why
do does did has have had will would can could should may might shall must
not no than then there their they them he she his her you your we our us me my
if so but also into onto upon about each every any some such
state name give find calculate determine write list identify describe explain
define mention what's whats
""".split())


def features(text):
    """Content words and word pairs (so 'standard deviation' !=
    'standard enthalpy'); filler and quiz command words are dropped."""

    words = [
        w
        for w in _TOKEN.findall((text or "").lower())
        if len(w) > 1 and w not in STOPWORDS
    ]

    return words + [f"{a}_{b}" for a, b in zip(words, words[1:])]


def _normalise(vector):
    length = math.sqrt(sum(v * v for v in vector.values()))

    return {k: v / length for k, v in vector.items()} if length else {}


def _cosine(a, b):
    if len(a) > len(b):
        a, b = b, a

    return sum(value * b.get(key, 0.0) for key, value in a.items())


class TfidfCentroidClassifier:

    def __init__(self, min_similarity=0.15, min_margin=0.05):
        self.min_similarity = min_similarity
        self.min_margin = min_margin
        self.idf = {}
        self.centroids = {}

    def _vector(self, text):
        counts = Counter(f for f in features(text) if f in self.idf)

        return _normalise({
            feature: (1 + math.log(count)) * self.idf[feature]
            for feature, count in counts.items()
        })

    def fit(self, texts, labels):
        texts, labels = list(texts), list(labels)

        if len(texts) != len(labels):
            raise ValueError("texts and labels must have the same length")

        if len(set(labels)) < 2:
            raise ValueError("need examples of at least two topics to train")

        document_frequency = Counter()

        for text in texts:
            document_frequency.update(set(features(text)))

        total = len(texts)

        self.idf = {
            feature: math.log((1 + total) / (1 + count)) + 1
            for feature, count in document_frequency.items()
        }

        sums = defaultdict(Counter)

        for text, label in zip(texts, labels):
            for feature, value in self._vector(text).items():
                sums[label][feature] += value

        self.centroids = {
            label: _normalise(dict(vector))
            for label, vector in sorted(sums.items())
        }

        return self

    def predict(self, text):
        """Return ``(label or None, confidence, similarity per topic)``.

        ``confidence`` is how far the best topic is ahead of the runner-up.
        """

        vector = self._vector(text)

        if not vector:
            return None, 0.0, {}

        scores = {
            label: round(_cosine(vector, centroid), 4)
            for label, centroid in self.centroids.items()
        }

        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))

        best_label, best = ranked[0]
        second = ranked[1][1] if len(ranked) > 1 else 0.0

        confidence = round(max(best - second, 0.0), 4)

        if best < self.min_similarity or confidence < self.min_margin:
            return None, confidence, scores

        return best_label, confidence, scores


def cross_validate(texts, labels, folds=5, seed=1, **classifier_options):
    """k-fold cross-validation. Abstentions count as wrong for ``accuracy``;
    ``accuracy_when_answered`` is the precision on what it chose to answer."""

    texts, labels = list(texts), list(labels)

    order = list(range(len(texts)))
    random.Random(seed).shuffle(order)

    evaluated = answered = correct = 0

    for fold in range(folds):
        held_out = {index for position, index in enumerate(order) if position % folds == fold}
        train = [i for i in range(len(texts)) if i not in held_out]

        if len({labels[i] for i in train}) < 2:
            continue

        classifier = TfidfCentroidClassifier(**classifier_options).fit(
            [texts[i] for i in train], [labels[i] for i in train]
        )

        for index in sorted(held_out):
            predicted, _, _ = classifier.predict(texts[index])

            evaluated += 1

            if predicted is not None:
                answered += 1
                correct += predicted == labels[index]

    return {
        "examples": evaluated,
        "folds": folds,
        "accuracy": round(correct / evaluated, 4) if evaluated else None,
        "coverage": round(answered / evaluated, 4) if evaluated else None,
        "accuracy_when_answered": round(correct / answered, 4) if answered else None,
    }
