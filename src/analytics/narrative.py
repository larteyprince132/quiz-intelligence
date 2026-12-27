"""A plain-English summary of a subject's computed statistics, written by Claude.

The model is given ONLY the computed facts (the ranked topics with their
intervals, the backtest verdict, the data limits) and told to use only those
numbers. Every number in its reply is then checked against the facts; a summary
containing a number that is not in the statistics is WITHHELD (kept in the file
with the offending numbers listed, but not shown to students). Results are
cached, so the same facts are never paid for twice.

    python -m src.analytics.narrative            # shows the worst-case cost, spends nothing
    python -m src.analytics.narrative --yes      # one call per forecastable subject
"""

import argparse
import json
import re
import sys
from pathlib import Path

# Allow launching this file directly (python path/to/script.py) as well as
# with `python -m`: make the repository root importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.analytics import priorities  # noqa: E402
from src.llm.errors import LLMError  # noqa: E402

PURPOSE = "analysis_narrative"
MAX_TOKENS = 3000
EFFORT = "medium"

SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "study_advice": {"type": "array", "items": {"type": "string"}},
        "caveats": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["summary", "study_advice", "caveats"],
    "additionalProperties": False,
}

SYSTEM = """You write short study notes for students preparing for the Ghana National Science & Maths Quiz (NSMQ).

You are given FACTS computed from past NSMQ questions. Rules:
- Use only the numbers that appear in the FACTS. Never calculate, round differently, or invent a number, year, count or percentage.
- Never predict or imply any exact question. These are statistics about how much of a paper each topic tends to take.
- Be honest about uncertainty: report the backtest result as given (including when the forecast did not beat the simple baselines) and mention that few seasons make the intervals wide. Say plainly when the forecast is uncertain.
- The topic labels may come from a draft taxonomy: do not overstate precision.
- Write for a secondary-school student: plain words, no jargon.
- summary: at most 120 words. study_advice: 3 to 5 short, practical points. caveats: 2 to 4 short points."""

_NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?%?")
_YEAR = re.compile(r"^(19|20)\d\d$")


# --------------------------------------------------------------------- facts

def facts_for(report, subject, top=8):
    """The only information the model is given about a subject."""

    entry = report["subjects"][subject]
    seasons = entry["seasons"]

    lines = [
        f"SUBJECT: {subject}",
        f"SEASONS WITH DATA ({len(seasons)}): " + ", ".join(str(y) for y in seasons),
        f"FORECAST FOR: {entry['target_year']}",
        "TOPICS, MOST LIKELY FIRST:",
    ]

    for rank, row in enumerate(entry["priorities"][:top], start=1):
        lines.append(
            f"{rank}. {row['topic']}: expected {row['expected_share']:.0%} of the questions "
            f"(80% interval {row['share_low']:.0%}-{row['share_high']:.0%}); "
            f"appears in {row['paper_rate']:.0%} of papers; trend {row['trend']}; "
            f"present in {row['seasons_present']} of {row['seasons_total']} seasons; "
            f"last season {row['last_share']:.0%}"
        )

    lines.append("BACKTEST: " + report["backtest"]["verdict"])
    lines.append("LIMITS:")
    lines.extend(f"- {limit}" for limit in report["limits"])

    return "\n".join(lines)


def unsupported_numbers(text, facts):
    """Numbers in ``text`` that are not in ``facts``. Small whole numbers (up to
    20) are allowed as counts and ordinals; percentages, decimals, years and
    larger numbers must come from the facts."""

    known = set(_NUMBER.findall(facts))
    found = []

    for token in _NUMBER.findall(text):
        plain_small = token.isdigit() and int(token) <= 20

        if plain_small or token in known or token in found:
            continue

        found.append(token)

    return found


# ---------------------------------------------------------------- generation

def generate_narrative(report, subject, client):
    facts = facts_for(report, subject)

    prompt = f"FACTS\n=====\n{facts}\n\nWrite the study notes for {subject}."

    try:
        result = client.complete(
            purpose=PURPOSE, model="analysis", system=SYSTEM, prompt=prompt, schema=SCHEMA,
            max_tokens=MAX_TOKENS, effort=EFFORT, use_cache=True,
        )

    except LLMError as error:
        return {"subject": subject, "error": str(error)}

    data = result.data
    text = " ".join([data["summary"], *data["study_advice"], *data["caveats"]])
    unsupported = unsupported_numbers(text, facts)

    return {
        "subject": subject,
        "summary": data["summary"],
        "study_advice": data["study_advice"],
        "caveats": data["caveats"],
        "unverified_numbers": unsupported,
        "withheld": bool(unsupported),
        "model": result.model,
        "cost_usd": result.cost_usd,
        "cached": result.cached,
    }


def forecastable_subjects(report):
    return [s for s, entry in report["subjects"].items() if entry["forecastable"]]


def add_narratives(report, client):
    report["narrative"] = {
        subject: generate_narrative(report, subject, client)
        for subject in forecastable_subjects(report)
    }

    return report


def estimate_cost(report, client):
    """Worst-case cost of writing every narrative, before anything is sent."""

    subjects = forecastable_subjects(report)

    if not subjects:
        return 0.0

    longest = max((facts_for(report, s) for s in subjects), key=len)

    per_call = client.estimate(
        model="analysis", prompt=longest, system=SYSTEM, max_tokens=MAX_TOKENS, schema=SCHEMA,
    )

    return per_call * len(subjects)


def make_client():
    from src.llm import factory

    return factory.get_client()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--report", default=str(priorities.OUTPUT_DIR / priorities.REPORT_NAME))
    parser.add_argument("--yes", action="store_true", help="make the model calls (this spends money)")
    parser.add_argument("--max-cost", type=float, default=0.50, help="refuse if the worst case exceeds this (USD)")
    args = parser.parse_args(argv)

    path = Path(args.report)

    if not path.exists():
        print(f"No report at {path}. Build it first: python -m src.analytics.priorities")
        return 2

    report = json.loads(path.read_text(encoding="utf-8"))

    try:
        client = make_client()
        worst = estimate_cost(report, client)

        count = len(forecastable_subjects(report))

        print(f"{count} narrative(s); worst case ${worst:.4f} (repeats are free).")

        if worst > args.max_cost:
            print(f"That exceeds --max-cost ${args.max_cost:.2f}: nothing was sent.")
            return 2

        if not args.yes:
            print(f"Re-run with --yes to spend up to ${worst:.4f}.")
            return 2

        add_narratives(report, client)

    except LLMError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    written = report["narrative"]
    withheld = sum(1 for n in written.values() if n.get("withheld"))

    print(f"Narratives written: {len(written)} (withheld: {withheld})")

    for subject, entry in written.items():
        if "error" in entry:
            print(f"  {subject}: {entry['error']}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
