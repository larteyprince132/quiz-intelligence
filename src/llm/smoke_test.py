"""A live end-to-end check of the Claude integration (three tiny calls).

Run it ON YOUR OWN MACHINE with your key set (a cloud session cannot hold a
Claude API key):

    export ANTHROPIC_API_KEY=...           # PowerShell: $env:ANTHROPIC_API_KEY="..."
    python -m src.llm.smoke_test           # shows the worst-case cost, spends nothing
    python -m src.llm.smoke_test --yes     # makes the three calls

  1. answer judge   one Haiku call that marks a paraphrased answer
  2. cache          the same call again, which must be free
  3. generation     one question, checked against the schema

It uses the small "dev_testing" budget, so the guard still applies. The real
cost is typically a fraction of a cent. Afterwards: python -m src.llm.status
"""

import argparse
import sys
from pathlib import Path

# Allow launching this file directly (python path/to/script.py) as well as
# with `python -m`: make the repository root importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.ai import quiz_ai  # noqa: E402
from src.llm import factory  # noqa: E402
from src.llm import judge as judge_module  # noqa: E402
from src.llm.errors import LLMError  # noqa: E402

PURPOSE = "dev_testing"

QUESTION = "Name the process by which green plants make their own food."
EXPECTED = "Photosynthesis"
STUDENT = "the process of photosynthesis"

GENERATION_PROMPT = (
    "Write ONE original, easy Senior High School physics quiz question about force, "
    "with its answer, a one-line solution, the topic, a difficulty from 1 to 5 and short style notes."
)


def _report(label, ok, detail):
    print(f"  {'PASS' if ok else 'FAIL'}  {label:<16} {detail}")

    return ok


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--yes", action="store_true", help="make the calls (this spends a little money)")
    args = parser.parse_args(argv)

    try:
        client = factory.get_client()

        worst = 2 * client.estimate(
            model="bulk", prompt="x" * 1500, system=judge_module.SYSTEM,
            max_tokens=judge_module.MAX_TOKENS, schema=judge_module.SCHEMA,
        ) + client.estimate(
            model="bulk", prompt=GENERATION_PROMPT, max_tokens=800, schema=quiz_ai.GENERATION_SCHEMA,
        )

        print(f"Worst case for the whole test: ${worst:.4f} (budget purpose '{PURPOSE}').")

        if not args.yes:
            print("Re-run with --yes to make the three calls.")
            return 2

        print("=" * 70)
        print("CLAUDE SMOKE TEST")
        print("=" * 70)

        results = []

        # 1. the judge
        first = client.complete(
            purpose=PURPOSE, model="bulk", system=judge_module.SYSTEM, schema=judge_module.SCHEMA,
            max_tokens=judge_module.MAX_TOKENS, effort="low",
            prompt=(
                f"<question>{QUESTION}</question>\n<expected_answer>{EXPECTED}</expected_answer>\n"
                f"<accepted_alternatives>\n(none)\n</accepted_alternatives>\n"
                f"<student_answer>{STUDENT}</student_answer>"
            ),
        )

        results.append(_report(
            "answer judge", first.data["verdict"] in ("correct", "incorrect") and first.cost_usd > 0,
            f"verdict={first.data['verdict']!r}  tokens {first.input_tokens}+{first.output_tokens}  "
            f"${first.cost_usd:.5f}  request {first.request_id}",
        ))

        # 2. the cache
        again = client.complete(
            purpose=PURPOSE, model="bulk", system=judge_module.SYSTEM, schema=judge_module.SCHEMA,
            max_tokens=judge_module.MAX_TOKENS, effort="low",
            prompt=(
                f"<question>{QUESTION}</question>\n<expected_answer>{EXPECTED}</expected_answer>\n"
                f"<accepted_alternatives>\n(none)\n</accepted_alternatives>\n"
                f"<student_answer>{STUDENT}</student_answer>"
            ),
        )

        results.append(_report(
            "cache", again.cached and again.cost_usd == 0.0 and again.data == first.data,
            f"repeat was {'free (cache hit)' if again.cached else 'NOT cached'}",
        ))

        # 3. generation
        generated = client.complete(
            purpose=PURPOSE, model="bulk", schema=quiz_ai.GENERATION_SCHEMA,
            max_tokens=800, effort="low", prompt=GENERATION_PROMPT, use_cache=False,
        )

        question = generated.data["questions"][0] if generated.data["questions"] else {}

        results.append(_report(
            "generation", bool(question.get("question")) and bool(question.get("answer")),
            f"{question.get('question', '')[:60]!r}  ${generated.cost_usd:.5f}",
        ))

        total = first.cost_usd + generated.cost_usd

        print(f"\nTotal spent: ${total:.5f}")
        print("See the full ledger with: python -m src.llm.status")

        return 0 if all(results) else 1

    except LLMError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
