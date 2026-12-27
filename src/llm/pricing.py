"""What a model call costs, from the token counts the API reports.

PRICES are USD per MILLION tokens, copied from the Claude API model table dated
``PRICES_AS_OF``. Prices change: check them before a large job, and override any
model in ``data/llm_prices.json`` (``{"models": {"<model>": {"input": .., "output": ..}}}``)
without touching code. A model with no price is an error, never a free call.

Cache pricing follows the documented multipliers: reads cost about 0.1x the
input price and 5-minute cache writes about 1.25x. ``input_tokens`` from the API
excludes cached tokens, so the three are priced separately.
"""

import json
import math
from pathlib import Path

from src import config

PRICES_AS_OF = "2026-12-10"

PRICES = {
    "claude-haiku-5-5": {
        "input": 0.10, "output": 0.50,
        # Haiku 5.5 charges more for prompts longer than 100K tokens.
        "long_threshold": 100_000, "long_input": 0.50, "long_output": 2.50,
    },
    "claude-sonnet-5-6": {"input": 2.00, "output": 10.00},
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00},
    "claude-opus-5-6": {"input": 4.00, "output": 20.00},
    "claude-opus-5-5": {"input": 4.00, "output": 20.00},
    # The most capable widely released model: choose it deliberately
    # (QI_MODEL_ANALYSIS) after raising the matching cap in data/llm_budget.json.
    "claude-fable-5-2": {"input": 8.00, "output": 40.00},
}

CACHE_READ_FACTOR = 0.1
CACHE_WRITE_FACTOR = 1.25

# Deliberately pessimistic (real text is about 4 characters per token) so the
# guard over-estimates rather than under-estimates.
CHARS_PER_TOKEN_ESTIMATE = 3
PROMPT_OVERHEAD_TOKENS = 50

PRICES_FILE = config.DATA_DIR / "llm_prices.json"


class UnknownModel(KeyError):
    """The model has no entry in the price table."""

    def __str__(self):
        return self.args[0]


def load_prices(path=None):
    """The default prices, with any per-model overrides from a JSON file."""

    prices = {model: dict(entry) for model, entry in PRICES.items()}

    path = Path(path) if path else PRICES_FILE

    if path.exists():
        for model, entry in json.loads(path.read_text(encoding="utf-8")).get("models", {}).items():
            prices.setdefault(model, {}).update(entry)

    return prices


def estimate_cost(
    model,
    input_tokens,
    output_tokens,
    cache_read_tokens=0,
    cache_creation_tokens=0,
    prices=None,
):
    """Cost in USD of one call, from the usage the API reports."""

    table = prices if prices is not None else PRICES

    if model not in table:
        raise UnknownModel(
            f"No price for model '{model}'. Add it to data/llm_prices.json before using it."
        )

    entry = table[model]

    prompt_tokens = input_tokens + cache_read_tokens + cache_creation_tokens
    long_prompt = prompt_tokens > entry.get("long_threshold", math.inf)

    input_price = entry["long_input"] if long_prompt else entry["input"]
    output_price = entry["long_output"] if long_prompt else entry["output"]

    return (
        input_tokens * input_price
        + cache_read_tokens * input_price * CACHE_READ_FACTOR
        + cache_creation_tokens * input_price * CACHE_WRITE_FACTOR
        + output_tokens * output_price
    ) / 1_000_000


def worst_case_cost(model, prompt_chars, max_tokens, prices=None):
    """The most a call can cost: a pessimistic prompt size, no caching, and an
    output that uses every one of ``max_tokens`` (thinking tokens included)."""

    input_tokens = math.ceil(prompt_chars / CHARS_PER_TOKEN_ESTIMATE) + PROMPT_OVERHEAD_TOKENS

    return estimate_cost(model, input_tokens, max_tokens, prices=prices)
