"""Where does the API credit stand?  ``python -m src.llm.status [--json]``

Reads the usage log in the state database (written by every model call) and
the caps in ``data/llm_budget.json``. Makes no model call.
"""

import argparse
import json
import sys
from pathlib import Path

# Allow launching this file directly (python path/to/script.py) as well as
# with `python -m`: make the repository root importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src import config  # noqa: E402
from src.db import state_db  # noqa: E402
from src.llm import budget as budget_module  # noqa: E402


def collect():
    conn = state_db.connect(config.STATE_DB)
    state_db.create_schema(conn)

    guard = budget_module.BudgetGuard(conn, budget_module.load_budget())
    report = guard.status()

    report["calls"] = dict(
        conn.execute("SELECT status, COUNT(*) FROM llm_usage GROUP BY status").fetchall()
    )

    report["by_model"] = state_db.usage_summary(conn)["by_model"]

    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)

    report = collect()

    if args.json:
        print(json.dumps(report, indent=2))
        return 0

    total = report["total"]

    print("=" * 70)
    print("LLM SPEND")
    print("=" * 70)
    print(f"Credit: ${total['cap']:.2f}   spent: ${total['spent']:.2f}   remaining: ${total['remaining']:.2f}")
    print(f"Calls: {'on' if report['enabled'] else 'SWITCHED OFF'}\n")
    print(f"{'purpose':<22}{'cap':>8}{'spent':>10}{'remaining':>11}")

    for name, entry in report["purposes"].items():
        print(f"{name:<22}{entry['cap']:>8.2f}{entry['spent']:>10.2f}{entry['remaining']:>11.2f}")

    if report["undeclared_spend"]:
        print("\nSpend on purposes with no cap:", report["undeclared_spend"])

    calls = report["calls"]

    print(
        f"\nCalls logged: {sum(calls.values())}   ok: {calls.get('ok', 0)}   "
        f"cache hits: {calls.get('cache_hit', 0)}   refused: {calls.get('refused', 0)}   "
        f"errors: {calls.get('error', 0)}"
    )

    for warning in report["warnings"]:
        print(f"WARNING: {warning}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
