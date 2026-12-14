import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from collections import Counter, defaultdict
import argparse
import json
import math
import os
import re
import sys

# Allow `python src/ai/quiz_ai.py ...` as well as `python -m src.ai.quiz_ai`:
# make the repository root importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src import config  # noqa: E402
from src.constants import (  # noqa: E402
    QUESTION_TYPES,
    SUBJECTS,
    normalize_question_type,
)


CORPUS = config.CORPUS_PATH

OUTPUT_DIR = config.AI_OUTPUT_DIR

MODEL = "gemini-3.7-flash"

FALLBACK_MODELS = [
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
]


# ============================================================
# TOPIC VOCABULARY
# ============================================================

TOPICS = {

    "mathematics": {
        "algebra": [
            "equation", "inequality", "factor", "factorize",
            "factorise", "polynomial", "quadratic", "root",
            "expression", "simultaneous"
        ],

        "calculus": [
            "differentiate", "derivative", "integrate",
            "integration", "inflexion", "limit", "tangent",
            "normal", "gradient", "stationary"
        ],

        "trigonometry": [
            "sin", "cos", "tan", "sine", "cosine",
            "tangent", "angle"
        ],

        "logarithms": [
            "log", "logarithm", "ln", "napier"
        ],

        "indices": [
            "index", "indices", "exponent", "power",
            "exponential"
        ],

        "sequences_series": [
            "sequence", "series", "arithmetic progression",
            "geometric progression", "ap", "gp", "common difference"
        ],

        "binomial": [
            "binomial", "expansion", "coefficient"
        ],

        "geometry": [
            "triangle", "quadrilateral", "polygon",
            "circle", "angle", "symmetry", "area",
            "perimeter", "volume"
        ],

        "coordinate_geometry": [
            "coordinate", "slope", "gradient", "line",
            "cartesian", "midpoint"
        ],

        "probability_statistics": [
            "probability", "mean", "median", "mode",
            "variance", "standard deviation", "statistics"
        ],

        "number_theory": [
            "prime", "divisible", "remainder", "integer",
            "factor", "multiple", "digit"
        ],
    },

    "physics": {
        "mechanics": [
            "force", "motion", "velocity", "acceleration",
            "displacement", "momentum", "energy", "work",
            "torque", "kinematics", "dynamics"
        ],

        "fluids": [
            "fluid", "pressure", "buoyancy", "density",
            "hydrostatic", "upthrust", "viscosity"
        ],

        "waves": [
            "wave", "frequency", "wavelength", "interference",
            "diffraction", "sound", "harmonic", "resonance"
        ],

        "thermal_physics": [
            "temperature", "heat", "thermal", "thermodynamic",
            "entropy", "specific heat", "expansion"
        ],

        "electricity": [
            "current", "voltage", "resistance", "circuit",
            "ohm", "charge", "electrical"
        ],

        "electrostatics": [
            "electrostatic", "electric field", "electric potential",
            "coulomb", "charge"
        ],

        "magnetism": [
            "magnetic", "magnetism", "magnetic field",
            "flux", "induction", "faraday", "lorentz"
        ],

        "optics": [
            "lens", "mirror", "reflection", "refraction",
            "optics", "image", "focal"
        ],

        "modern_physics": [
            "photoelectric", "photon", "quantum",
            "relativity", "atomic", "spectral"
        ],

        "nuclear_physics": [
            "nuclear", "radioactive", "fission",
            "fusion", "half-life", "decay"
        ],

        "semiconductors": [
            "semiconductor", "diode", "transistor",
            "pn junction", "bipolar"
        ],
    },

    "chemistry": {
        "atomic_structure": [
            "atom", "electron", "proton", "neutron",
            "isotope", "orbital", "quantum"
        ],

        "periodicity": [
            "periodic", "periodicity", "group",
            "period", "ionization", "electronegativity"
        ],

        "chemical_bonding": [
            "bond", "ionic", "covalent", "metallic",
            "bonding", "dipole", "polarity"
        ],

        "stoichiometry": [
            "mole", "molar", "stoichiometry", "mass",
            "concentration", "limiting reagent"
        ],

        "gases": [
            "gas", "pressure", "volume", "ideal gas",
            "boyle", "charles", "partial pressure"
        ],

        "energetics": [
            "enthalpy", "heat", "energy", "exothermic",
            "endothermic", "hess"
        ],

        "equilibrium": [
            "equilibrium", "le chatelier", "equilibrium constant"
        ],

        "kinetics": [
            "rate", "reaction rate", "kinetics",
            "activation energy", "catalyst"
        ],

        "acids_bases": [
            "acid", "base", "ph", "neutralization",
            "buffer", "indicator"
        ],

        "redox_electrochemistry": [
            "oxidation", "reduction", "redox",
            "electrolysis", "electrode", "cell"
        ],

        "organic": [
            "organic", "hydrocarbon", "alkane", "alkene",
            "alkyne", "alcohol", "ester", "ketone",
            "aldehyde", "amine", "isomer"
        ],

        "qualitative_analysis": [
            "test", "precipitate", "qualitative",
            "reagent", "ion", "identify"
        ],
    },

    "biology": {
        "cell_biology": [
            "cell", "organelle", "membrane", "mitosis",
            "cytoplasm", "nucleus"
        ],

        "genetics": [
            "gene", "genetic", "chromosome", "allele",
            "inheritance", "dna", "rna", "mutation"
        ],

        "ecology": [
            "ecosystem", "ecology", "food chain",
            "population", "community", "habitat",
            "succession", "eutrophication"
        ],

        "plant_biology": [
            "plant", "photosynthesis", "xylem", "phloem",
            "root", "stem", "leaf", "flower"
        ],

        "human_physiology": [
            "human", "blood", "heart", "kidney",
            "respiration", "hormone", "nervous"
        ],

        "reproduction": [
            "reproduction", "fertilization", "gamete",
            "embryo", "ovary", "testis"
        ],

        "microbiology": [
            "bacteria", "virus", "fungi", "protozoa",
            "microorganism", "pathogen"
        ],

        "classification": [
            "phylum", "classification", "taxonomy",
            "species", "genus", "kingdom"
        ],

        "evolution": [
            "evolution", "natural selection",
            "adaptation", "darwin"
        ],

        "biochemistry": [
            "protein", "enzyme", "lipid", "carbohydrate",
            "amino acid", "metabolism"
        ],
    },
}


# Topic keywords match WHOLE WORDS only (an optional plural "s"/"es" is
# allowed). Plain substring matching made "ion" match "question",
# "ap" match "graph", "sin" match "single", and so on.

def _term_pattern(term):
    return re.compile(
        r"(?<![a-z0-9])"
        + re.escape(term)
        + r"(?:es|s)?(?![a-z0-9])"
    )


TOPIC_PATTERNS = {
    subject: {
        topic: [_term_pattern(word) for word in words]
        for topic, words in topics.items()
    }
    for subject, topics in TOPICS.items()
}


# ============================================================
# TEXT UTILITIES
# ============================================================

def tokenize(text):
    if not text:
        return []

    text = text.lower()

    return re.findall(
        r"[a-z0-9]+(?:['’\-][a-z0-9]+)*",
        text,
    )


def clean(text):
    if text is None:
        return ""

    return re.sub(
        r"\s+",
        " ",
        str(text),
    ).strip()


# ============================================================
# CORPUS
# ============================================================

class Corpus:

    def __init__(self, path=CORPUS):
        self.path = path
        self.records = []

        # term -> {record_index: term_frequency}
        self.index = defaultdict(dict)

        self.doc_lengths = []
        self.document_frequency = Counter()

        self.avgdl = 0.0

        self._load()
        self._build_index()

    def _load(self):
        with self.path.open(
            "r",
            encoding="utf-8",
        ) as file:

            for line in file:

                if not line.strip():
                    continue

                record = json.loads(line)

                question = clean(
                    record.get(
                        "question_text"
                    )
                )

                if len(question) < 10:
                    continue

                self.records.append(record)

    def _build_index(self):

        total_length = 0

        for idx, record in enumerate(
            self.records
        ):

            text = clean(
                record.get(
                    "question_text"
                )
            )

            tokens = tokenize(text)

            total_length += len(tokens)

            self.doc_lengths.append(
                len(tokens)
            )

            counts = Counter(tokens)

            for term, frequency in counts.items():

                self.index[
                    term
                ][idx] = frequency

            for term in counts:
                self.document_frequency[
                    term
                ] += 1

        if self.records:
            self.avgdl = (
                total_length
                / len(self.records)
            )

        # Subject and primary topic are properties of a record, so compute
        # them once here instead of for every posting / every quiz.
        self.subjects = [
            self.subject_of(record)
            for record in self.records
        ]

        self.topics = [
            self.primary_topic(record)
            for record in self.records
        ]

    # --------------------------------------------------------
    # METADATA
    # --------------------------------------------------------

    def subject_of(self, record):

        subject = (
            record.get(
                "metadata",
                {},
            ).get("subject")
        )

        if subject:
            return subject.lower()

        text = clean(
            record.get(
                "question_text"
            )
        ).lower()

        for subject in TOPIC_PATTERNS:

            for patterns in TOPIC_PATTERNS[
                subject
            ].values():

                if any(
                    pattern.search(text)
                    for pattern in patterns
                ):
                    return subject

        return None

    def topic_scores(self, record):

        subject = self.subject_of(
            record
        )

        if not subject:
            return {}

        text = clean(
            record.get(
                "question_text"
            )
        ).lower()

        scores = {}

        for topic, patterns in TOPIC_PATTERNS.get(
            subject,
            {},
        ).items():

            score = 0

            for pattern in patterns:

                if pattern.search(text):
                    score += 1

            if score:
                scores[topic] = score

        return scores

    def primary_topic(self, record):

        scores = self.topic_scores(
            record
        )

        if not scores:
            return "unknown"

        return max(
            scores,
            key=scores.get,
        )

    # --------------------------------------------------------
    # BM25 RETRIEVAL
    # --------------------------------------------------------

    def retrieve(
        self,
        query,
        k=8,
        subject=None,
        question_type=None,
    ):

        question_type = normalize_question_type(
            question_type
        )

        query_tokens = tokenize(
            query
        )

        if not query_tokens:
            return []

        N = len(self.records)

        k1 = 1.5
        b = 0.75

        scores = defaultdict(float)

        for term in set(
            query_tokens
        ):

            postings = self.index.get(
                term
            )

            if not postings:
                continue

            df = self.document_frequency[
                term
            ]

            idf = math.log(
                1
                + (
                    N - df + 0.5
                )
                / (
                    df + 0.5
                )
            )

            for idx, tf in postings.items():

                record = self.records[
                    idx
                ]

                if subject:
                    if self.subjects[idx] != subject:
                        continue

                if question_type:
                    actual_type = (
                        record.get(
                            "question_type"
                        )
                        or "standard"
                    )

                    if actual_type != question_type:
                        continue

                dl = self.doc_lengths[
                    idx
                ]

                denominator = (
                    tf
                    + k1
                    * (
                        1
                        - b
                        + b
                        * dl
                        / max(
                            self.avgdl,
                            1,
                        )
                    )
                )

                contribution = (
                    idf
                    * (
                        tf
                        * (
                            k1 + 1
                        )
                        / denominator
                    )
                )

                scores[idx] += (
                    contribution
                )

        ranked = sorted(
            scores.items(),
            key=lambda item: item[1],
            reverse=True,
        )

        results = []

        for idx, score in ranked[:k]:

            record = self.records[
                idx
            ].copy()

            record[
                "_retrieval_score"
            ] = round(
                score,
                4,
            )

            record[
                "_subject"
            ] = self.subjects[idx]

            record[
                "_topic"
            ] = self.topics[idx]

            results.append(
                record
            )

        return results

    # --------------------------------------------------------
    # PATTERN ANALYSIS
    # --------------------------------------------------------

    def pattern_profile(
        self,
        subject=None,
        question_type=None,
    ):

        question_type = normalize_question_type(
            question_type
        )

        topic_counts = Counter()
        topic_years = defaultdict(
            set
        )

        subject_records = []

        for idx, record in enumerate(
            self.records
        ):

            if subject and (
                self.subjects[idx] != subject
            ):
                continue

            actual_type = (
                record.get(
                    "question_type"
                )
                or "standard"
            )

            if question_type and (
                actual_type
                != question_type
            ):
                continue

            subject_records.append(
                record
            )

            topic = self.topics[idx]

            if topic == "unknown":
                continue

            topic_counts[
                topic
            ] += 1

            year = (
                record.get(
                    "metadata",
                    {},
                ).get("year")
            )

            if year:

                topic_years[
                    topic
                ].add(
                    int(year)
                )

        if not subject_records:
            return []

        years = []

        for record in subject_records:

            year = (
                record.get(
                    "metadata",
                    {},
                ).get("year")
            )

            if year:
                years.append(
                    int(year)
                )

        latest_year = (
            max(years)
            if years
            else None
        )

        results = []

        for topic, frequency in (
            topic_counts.items()
        ):

            years_seen = sorted(
                topic_years[
                    topic
                ]
            )

            recurrence = len(
                years_seen
            )

            recent_count = 0

            if latest_year:

                recent_window = {
                    year
                    for year in years_seen
                    if year
                    >= latest_year - 3
                }

                recent_count = len(
                    recent_window
                )

            frequency_score = math.log1p(
                frequency
            )

            recurrence_score = (
                recurrence
            )

            recent_score = (
                recent_count * 1.5
            )

            total_score = (
                frequency_score
                + recurrence_score
                + recent_score
            )

            results.append(
                {
                    "topic": topic,
                    "frequency": frequency,
                    "years_seen": years_seen,
                    "recurrence": recurrence,
                    "recent_years": recent_count,
                    "forecast_score": round(
                        total_score,
                        3,
                    ),
                }
            )

        results.sort(
            key=lambda x:
            x["forecast_score"],
            reverse=True,
        )

        return results


# ============================================================
# GEMINI
# ============================================================

ATTEMPTS_PER_MODEL = 3

# HTTP statuses that are worth retrying: rate limiting and transient
# server-side failures. Everything else (400, 401, 403, 404, ...) is a
# problem with the request or the credentials and will not fix itself.
RETRYABLE_STATUS_CODES = frozenset(
    {429, 500, 502, 503, 504}
)


class InvalidModelOutput(RuntimeError):
    """The model answered, but not with usable JSON."""


def get_client():

    key = os.getenv(
        "GEMINI_API_KEY"
    )

    if not key:
        raise RuntimeError(
            "GEMINI_API_KEY is not set.\n"
            "Set it in your environment first, e.g.\n"
            '  PowerShell:  $env:GEMINI_API_KEY="YOUR_KEY"\n'
            "  bash/zsh:    export GEMINI_API_KEY=YOUR_KEY"
        )

    # Imported lazily so the corpus/analytics code (and the app's start-up)
    # work without the SDK being importable.
    from google import genai

    return genai.Client(
        api_key=key
    )


def is_retryable(error):
    """Decide from the error's TYPE, never from digits in its message."""

    if isinstance(
        error,
        (
            InvalidModelOutput,
            ConnectionError,
            TimeoutError,
        ),
    ):
        return True

    code = getattr(
        error,
        "code",
        None,
    )

    return (
        isinstance(code, int)
        and code in RETRYABLE_STATUS_CODES
    )


def parse_model_json(text):
    """Parse the model's reply, tolerating prose around the JSON."""

    if not text or not text.strip():
        raise InvalidModelOutput(
            "Gemini returned an empty response."
        )

    try:
        return json.loads(text)

    except json.JSONDecodeError:
        pass

    decoder = json.JSONDecoder()

    for index, character in enumerate(text):

        if character not in "{[":
            continue

        try:
            value, _ = decoder.raw_decode(
                text[index:]
            )

            return value

        except json.JSONDecodeError:
            continue

    raise InvalidModelOutput(
        "Gemini returned invalid JSON."
    )


def call_gemini(prompt):
    """
    Robust Gemini caller.

    Retries transient failures (429/5xx, network errors, unusable replies)
    with exponential backoff, then falls back through the model list.
    Non-transient errors are raised immediately.
    """

    from google.genai import types

    client = get_client()

    last_error = None

    for model in FALLBACK_MODELS:

        for attempt in range(
            ATTEMPTS_PER_MODEL
        ):

            try:

                print(
                    f"Using model: {model} "
                    f"(attempt {attempt + 1}/"
                    f"{ATTEMPTS_PER_MODEL})"
                )

                response = client.models.generate_content(
                    model=model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                    ),
                )

                return parse_model_json(
                    response.text
                )

            except Exception as error:

                if not is_retryable(error):
                    raise

                last_error = error

                print(
                    f"Temporary error from {model}: "
                    f"{error}"
                )

                if attempt < ATTEMPTS_PER_MODEL - 1:

                    wait_seconds = 2 ** attempt

                    print(
                        f"Retrying in "
                        f"{wait_seconds} seconds..."
                    )

                    time.sleep(
                        wait_seconds
                    )

                else:

                    print(
                        f"{model} failed after "
                        f"{ATTEMPTS_PER_MODEL} attempts."
                    )

    raise RuntimeError(
        "All Gemini models failed. "
        f"Last error: {last_error}"
    )


# ============================================================
# OUTPUT FILES
# ============================================================

def _write_json_atomic(path, data):
    """Write JSON so readers never see a half-written file."""

    temp_path = path.with_name(
        f".{path.name}.{uuid.uuid4().hex}.tmp"
    )

    with temp_path.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2,
        )

    os.replace(
        temp_path,
        path,
    )


def save_output(mode, output):
    """Persist one AI result.

    Every run gets its own immutable file, so concurrent users can no longer
    overwrite each other. ``latest_<mode>.json`` is still updated (atomically)
    for anything that reads the newest result.
    """

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    stamp = datetime.now(
        timezone.utc
    ).strftime("%Y%m%dT%H%M%S%fZ")

    unique_path = (
        OUTPUT_DIR
        / f"{mode}_{stamp}_{uuid.uuid4().hex[:8]}.json"
    )

    output["output_path"] = str(
        unique_path
    )

    _write_json_atomic(
        unique_path,
        output,
    )

    _write_json_atomic(
        OUTPUT_DIR / f"latest_{mode}.json",
        output,
    )

    return output


# ============================================================
# GENERATION
# ============================================================

def generate_questions(
    corpus,
    subject,
    question_type,
    count,
    topic=None,
):

    question_type = normalize_question_type(
        question_type
    )

    search_query = " ".join(
        [
            subject,
            question_type or "",
            topic or "",
        ]
    )

    examples = corpus.retrieve(
        search_query,
        k=10,
        subject=subject,
        question_type=question_type,
    )

    profile = corpus.pattern_profile(
        subject=subject,
        question_type=question_type,
    )[:10]

    example_text = []

    for number, example in enumerate(
        examples,
        start=1,
    ):

        example_text.append(
            f"""EXAMPLE {number}
Type: {example.get("question_type")}
Topic: {example.get("_topic")}
Question: {example.get("question_text")}
Answer: {example.get("answer")}
"""
        )

    profile_text = json.dumps(
        profile,
        ensure_ascii=False,
        indent=2,
    )

    prompt = f"""
You are the generation engine of Quiz Intelligence,
an AI system trained to understand the style of Ghanaian
National Science & Maths Quiz (NSMQ) questions.

Your task is NOT to copy historical questions.

You must create ORIGINAL questions that feel naturally
written in the same competition tradition.

TARGET SUBJECT:
{subject}

TARGET QUESTION TYPE:
{question_type}

TARGET TOPIC:
{topic or "Use the strongest recurring patterns."}

NUMBER OF QUESTIONS:
{count}

HISTORICAL PATTERN PROFILE:
{profile_text}

HISTORICAL EXAMPLES FOR STYLE REFERENCE:
{"".join(example_text)}

Rules:

1. Do not reproduce an example.
2. Do not merely change numbers in an example.
3. Create genuinely new questions.
4. Preserve the characteristic concise NSMQ wording.
5. Make answers scientifically/mathematically correct.
6. Avoid ambiguous questions.
7. Match the target question type exactly.
8. For riddles, clues should progressively narrow the answer.
9. For true/false, make statements precise and defensible.
10. For speed race questions, favor short-answer questions.
11. For standard questions, use the style suggested by the examples.
12. Include a brief solution where useful.
13. Prefer curriculum-relevant concepts.
14. Do not invent fake scientific facts.

Return ONLY valid JSON with this structure:

{{
  "questions": [
    {{
      "question": "...",
      "answer": "...",
      "solution": "...",
      "topic": "...",
      "difficulty": 1,
      "style_notes": "..."
    }}
  ]
}}
"""

    result = call_gemini(prompt)

    output = {
        "mode": "generation",
        "subject": subject,
        "question_type": question_type,
        "topic": topic,
        "historical_examples": [
            {
                "question": e.get(
                    "question_text"
                ),
                "answer": e.get(
                    "answer"
                ),
                "source": e.get(
                    "sources",
                    [],
                ),
            }
            for e in examples
        ],
        "result": result,
    }

    return save_output(
        "generation",
        output,
    )


# ============================================================
# FORECASTING
# ============================================================

def forecast(
    corpus,
    subject,
    question_type=None,
    count=10,
):

    question_type = normalize_question_type(
        question_type
    )

    profile = corpus.pattern_profile(
        subject=subject,
        question_type=question_type,
    )

    top_topics = profile[
        :10
    ]

    examples = []

    for topic in top_topics[:5]:

        topic_name = topic[
            "topic"
        ]

        candidates = [
            r
            for idx, r in enumerate(
                corpus.records
            )
            if corpus.subjects[idx]
            == subject
            and corpus.topics[idx]
            == topic_name
        ]

        candidates.sort(
            key=lambda r:
            (
                r.get(
                    "metadata",
                    {},
                ).get("year")
                or 0
            ),
            reverse=True,
        )

        examples.extend(
            candidates[:2]
        )

    example_text = []

    for e in examples[:12]:

        example_text.append(
            f"""
Topic: {corpus.primary_topic(e)}
Year: {e.get("metadata", {}).get("year")}
Type: {e.get("question_type")}
Question: {e.get("question_text")}
Answer: {e.get("answer")}
"""
        )

    prompt = f"""
You are the forecasting engine of Quiz Intelligence.

Analyze historical NSMQ question patterns and produce
a FORECAST of concepts and question constructions that
are worth watching in future NSMQ contests.

Important:
This is probabilistic forecasting, NOT certainty.

Subject:
{subject}

Question type:
{question_type or "all"}

Recurring topic profile:
{json.dumps(top_topics, indent=2)}

Representative historical questions:
{"".join(example_text)}

Think about:

- topics that recur across many years
- topics that disappear and later return
- recent recurrence
- question formats
- conceptual variation
- likely follow-up concepts
- balance between familiar and less frequently tested areas

Do NOT claim that any exact question will appear.

Return JSON:

{{
  "forecast": [
    {{
      "topic": "...",
      "concept": "...",
      "likelihood": 0.0,
      "reason": "...",
      "possible_question_direction": "..."
    }}
  ]
}}

Return exactly {count} forecast candidates.
"""

    result = call_gemini(prompt)

    output = {
        "mode": "forecast",
        "subject": subject,
        "question_type": question_type,
        "pattern_profile": top_topics,
        "result": result,
    }

    return save_output(
        "forecast",
        output,
    )


# ============================================================
# SEARCH
# ============================================================

def search(
    corpus,
    query,
    k,
):

    results = corpus.retrieve(
        query,
        k=k,
    )

    return results


# ============================================================
# PRINT HELPERS
# ============================================================

def print_generation(data):

    print()
    print("=" * 70)
    print("QUIZ INTELLIGENCE — GENERATED QUESTIONS")
    print("=" * 70)

    result = data[
        "result"
    ]

    questions = (
        result.get(
            "questions",
            []
        )
        if isinstance(
            result,
            dict
        )
        else []
    )

    for i, q in enumerate(
        questions,
        start=1,
    ):

        print()
        print(
            f"{i}. {q.get('question')}"
        )

        print(
            f"   Answer: {q.get('answer')}"
        )

        if q.get("solution"):
            print(
                f"   Solution: {q.get('solution')}"
            )

        print(
            f"   Topic: {q.get('topic')}"
        )

        print(
            f"   Difficulty: {q.get('difficulty')}"
        )

        print(
            f"   Style: {q.get('style_notes')}"
        )


def print_forecast(data):

    print()
    print("=" * 70)
    print("QUIZ INTELLIGENCE — FUTURE FORECAST")
    print("=" * 70)

    result = data[
        "result"
    ]

    forecasts = (
        result.get(
            "forecast",
            []
        )
        if isinstance(
            result,
            dict
        )
        else []
    )

    for i, item in enumerate(
        forecasts,
        start=1,
    ):

        likelihood = (
            item.get(
                "likelihood",
                0,
            )
        )

        print()
        print(
            f"{i}. {item.get('topic')}"
        )

        print(
            f"   Concept: {item.get('concept')}"
        )

        print(
            f"   Likelihood: {likelihood}"
        )

        print(
            f"   Reason: {item.get('reason')}"
        )

        print(
            f"   Direction: "
            f"{item.get('possible_question_direction')}"
        )


def print_search(results):

    print()
    print("=" * 70)
    print("QUIZ INTELLIGENCE — SEARCH")
    print("=" * 70)

    for i, record in enumerate(
        results,
        start=1,
    ):

        metadata = record.get(
            "metadata",
            {},
        )

        print()
        print(
            f"{i}. "
            f"{record.get('question_text')}"
        )

        print(
            f"   Answer: "
            f"{record.get('answer')}"
        )

        print(
            f"   Subject: "
            f"{record.get('_subject')}"
        )

        print(
            f"   Topic: "
            f"{record.get('_topic')}"
        )

        print(
            f"   Type: "
            f"{record.get('question_type')}"
        )

        print(
            f"   Year: "
            f"{metadata.get('year')}"
        )

        print(
            f"   Score: "
            f"{record.get('_retrieval_score')}"
        )


# ============================================================
# MAIN
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "Quiz Intelligence AI Engine"
        )
    )

    subparsers = (
        parser.add_subparsers(
            dest="command",
            required=True,
        )
    )

    generate_parser = (
        subparsers.add_parser(
            "generate"
        )
    )

    generate_parser.add_argument(
        "--subject",
        required=True,
        choices=list(SUBJECTS),
    )

    generate_parser.add_argument(
        "--type",
        default="standard",
        choices=list(QUESTION_TYPES),
    )

    generate_parser.add_argument(
        "--topic",
        default=None,
    )

    generate_parser.add_argument(
        "--count",
        type=int,
        default=5,
    )

    forecast_parser = (
        subparsers.add_parser(
            "forecast"
        )
    )

    forecast_parser.add_argument(
        "--subject",
        required=True,
        choices=list(SUBJECTS),
    )

    forecast_parser.add_argument(
        "--type",
        default=None,
    )

    forecast_parser.add_argument(
        "--count",
        type=int,
        default=10,
    )

    search_parser = (
        subparsers.add_parser(
            "search"
        )
    )

    search_parser.add_argument(
        "query"
    )

    search_parser.add_argument(
        "--count",
        type=int,
        default=10,
    )

    args = parser.parse_args()

    print(
        "Loading Quiz Intelligence corpus..."
    )

    corpus = Corpus()

    print(
        f"Loaded {len(corpus.records)} usable questions."
    )

    if args.command == "generate":

        data = generate_questions(
            corpus,
            subject=args.subject,
            question_type=args.type,
            count=args.count,
            topic=args.topic,
        )

        print_generation(
            data
        )

        return

    if args.command == "forecast":

        data = forecast(
            corpus,
            subject=args.subject,
            question_type=args.type,
            count=args.count,
        )

        print_forecast(
            data
        )

        return

    if args.command == "search":

        results = search(
            corpus,
            args.query,
            args.count,
        )

        print_search(
            results
        )

        return


if __name__ == "__main__":
    main()