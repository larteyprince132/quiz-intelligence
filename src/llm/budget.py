"""The spend guard: no model call is made unless it fits every cap.

Caps live in ``data/llm_budget.json`` (a total hard cap for the whole API
credit plus one cap per PURPOSE). The guard runs BEFORE each call, against the
worst-case cost of that call and the spend already recorded in the state
database, so the credit cannot be overrun by a single large job or a loop.
An undeclared purpose is refused. ``QI_LLM_DISABLED=1`` (or ``"enabled": false``)
switches every call off.

Raising a cap is a decision for the project owner: edit the file. The
Console's workspace spend limit is the second line of defence and should be
set to the same total.
"""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from src import config
from src.db import state_db
from src.llm.errors import BudgetExceeded

BUDGET_FILE = config.DATA_DIR / "llm_budget.json"

EPSILON = 1e-9


@dataclass
class Budget:
    total_cap_usd: float
    purposes: dict = field(default_factory=dict)
    warn_fraction: float = 0.8
    enabled: bool = True


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def load_budget(path=None):
    path = Path(path) if path else BUDGET_FILE
    data = json.loads(path.read_text(encoding="utf-8"))

    total = data.get("total_cap_usd")

    if not _number(total) or total < 0:
        raise ValueError("total_cap_usd must be a number >= 0")

    purposes = data.get("purposes")

    if not isinstance(purposes, dict) or not purposes:
        raise ValueError("purposes must be a non-empty object of purpose -> cap in USD")

    for name, cap in purposes.items():
        if not _number(cap) or cap < 0:
            raise ValueError(f"purposes['{name}'] must be a number >= 0")

        if cap > total:
            raise ValueError(f"purposes['{name}'] ({cap}) exceeds the total cap ({total})")

    warn = data.get("warn_fraction", 0.8)

    if not _number(warn) or not 0 < warn <= 1:
        raise ValueError("warn_fraction must be between 0 and 1")

    return Budget(
        total_cap_usd=float(total),
        purposes={name: float(cap) for name, cap in purposes.items()},
        warn_fraction=float(warn),
        enabled=bool(data.get("enabled", True)),
    )


class BudgetGuard:

    def __init__(self, conn, budget):
        self.conn = conn
        self.budget = budget

    # ------------------------------------------------------------------ spend

    def spent(self, purpose=None):
        if purpose is None:
            return state_db.total_cost(self.conn)

        return self.conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0.0) FROM llm_usage WHERE purpose = ?",
            (purpose,),
        ).fetchone()[0]

    def _spent_by_purpose(self):
        return dict(
            self.conn.execute(
                "SELECT purpose, COALESCE(SUM(cost_usd), 0.0) FROM llm_usage GROUP BY purpose"
            ).fetchall()
        )

    # ------------------------------------------------------------------ check

    def _switched_off(self):
        return (not self.budget.enabled) or os.environ.get("QI_LLM_DISABLED", "") not in ("", "0")

    def check(self, purpose, projected_cost):
        """Raise ``BudgetExceeded`` unless a call costing up to
        ``projected_cost`` fits the purpose cap and the total cap."""

        if self._switched_off():
            raise BudgetExceeded("Model calls are switched off (QI_LLM_DISABLED or budget 'enabled': false).")

        cap = self.budget.purposes.get(purpose)

        if cap is None:
            raise BudgetExceeded(
                f"The purpose '{purpose}' has no budget. Declare it in data/llm_budget.json "
                "(raising spend is the project owner's decision)."
            )

        total_spent = self.spent()

        if total_spent + projected_cost > self.budget.total_cap_usd + EPSILON:
            raise BudgetExceeded(
                f"Refused: this call (up to ${projected_cost:.4f}) would pass the total cap of "
                f"${self.budget.total_cap_usd:.2f} (${total_spent:.4f} already spent)."
            )

        purpose_spent = self.spent(purpose)

        if purpose_spent + projected_cost > cap + EPSILON:
            raise BudgetExceeded(
                f"Refused: this call (up to ${projected_cost:.4f}) would pass the '{purpose}' cap of "
                f"${cap:.2f} (${purpose_spent:.4f} already spent)."
            )

    # ----------------------------------------------------------------- status

    def status(self):
        by_purpose = self._spent_by_purpose()
        total_spent = sum(by_purpose.values())

        purposes = {
            name: {
                "cap": cap,
                "spent": by_purpose.get(name, 0.0),
                "remaining": cap - by_purpose.get(name, 0.0),
            }
            for name, cap in sorted(self.budget.purposes.items())
        }

        warnings = []

        for name, entry in purposes.items():
            if entry["cap"] and entry["spent"] / entry["cap"] >= self.budget.warn_fraction:
                warnings.append(
                    f"{name}: {entry['spent'] / entry['cap']:.0%} of its ${entry['cap']:.2f} cap used"
                )

        cap = self.budget.total_cap_usd

        if cap and total_spent / cap >= self.budget.warn_fraction:
            warnings.append(f"total: {total_spent / cap:.0%} of the ${cap:.2f} credit used")

        return {
            "enabled": not self._switched_off(),
            "total": {"cap": cap, "spent": total_spent, "remaining": cap - total_spent},
            "purposes": purposes,
            "undeclared_spend": {
                name: spent for name, spent in sorted(by_purpose.items())
                if name not in self.budget.purposes and spent
            },
            "warnings": warnings,
        }
