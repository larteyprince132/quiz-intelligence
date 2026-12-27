"""Assemble the real client from the project's configuration.

Kept apart from ``client.py`` so tests (and offline tools) can build a client
with fakes. Nothing here makes a model call.
"""

import os

from src import config
from src.db import state_db
from src.llm import budget as budget_module
from src.llm.client import LLMClient
from src.llm.judge import LLMJudge


def get_client():
    """A client wired to the state database, the budget file and the models."""

    conn = state_db.connect(config.STATE_DB)
    state_db.create_schema(conn)

    guard = budget_module.BudgetGuard(conn, budget_module.load_budget())

    return LLMClient(conn, guard)


def get_judge():
    """The answer judge, or None. Opt-in: set QI_LLM_GRADING=1. Any problem
    setting it up (for example an unreadable budget file) means no judge, so
    the app keeps working with the free grading tiers."""

    if os.environ.get("QI_LLM_GRADING") != "1":
        return None

    try:
        return LLMJudge(get_client())

    except (OSError, ValueError):
        return None
