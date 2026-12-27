"""Assemble the real client from the project's configuration.

Kept apart from ``client.py`` so tests (and offline tools) can build a client
with fakes. Nothing here makes a model call.
"""

import os

from src import config
from src.db import state_db
from src.llm import budget as budget_module
from src.llm.client import LLMClient
from src.llm.errors import LLMError, LLMUnavailable
from src.llm.judge import LLMJudge


def get_client():
    """A client wired to the state database, the budget file and the models."""

    conn = state_db.connect(config.STATE_DB)
    state_db.create_schema(conn)

    # No readable budget means no spending: fail closed, with a clear reason.
    try:
        budget = budget_module.load_budget()

    except FileNotFoundError as error:
        raise LLMUnavailable(
            f"The budget file {budget_module.BUDGET_FILE} is missing, so model calls are blocked. "
            "Run from the repository root or restore data/llm_budget.json."
        ) from error

    except ValueError as error:
        raise LLMUnavailable(
            f"The budget file {budget_module.BUDGET_FILE} is invalid ({error}), so model calls are blocked."
        ) from error

    return LLMClient(conn, budget_module.BudgetGuard(conn, budget))


def get_judge():
    """The answer judge, or None. Opt-in: set QI_LLM_GRADING=1. Any problem
    setting it up (for example an unreadable budget file) means no judge, so
    the app keeps working with the free grading tiers."""

    if os.environ.get("QI_LLM_GRADING") != "1":
        return None

    try:
        return LLMJudge(get_client())

    except (LLMError, OSError, ValueError):
        return None
