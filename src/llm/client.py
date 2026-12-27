"""The one place the app talks to Claude.

Every call goes through ``LLMClient.complete`` which, in order:

  1. answers from the response cache if the identical request was made before
     (free, and needs no credentials);
  2. computes the WORST-CASE cost and asks the budget guard, refusing the call
     before it is made if it could pass a cap;
  3. calls the Anthropic SDK (which itself retries transient errors);
  4. logs the exact usage and cost, success or failure, in the state database;
  5. rejects refusals, cut-off or schema-breaking output instead of passing
     them on, and only then caches the answer.

Requests are kept minimal on purpose: the model alias, ``max_tokens``, an explicit
``effort`` and, for JSON, ``output_config.format``. No temperature/top_p/prefill/
forced tool choice: the current models reject them.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Optional

from src import config
from src.db import state_db
from src.llm import pricing, schema as schema_module
from src.llm.errors import (
    BudgetExceeded,
    LLMBadOutput,
    LLMError,
    LLMRefusal,
    LLMUnavailable,
)

PROVIDER = "anthropic"

NO_CREDENTIALS = (
    "No Anthropic credentials found. Set the ANTHROPIC_API_KEY environment variable "
    "(or sign in with `ant auth login`)."
)


@dataclass
class LLMResult:
    text: str
    data: Optional[object]
    model: str
    purpose: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    cost_usd: float = 0.0
    request_id: Optional[str] = None
    stop_reason: Optional[str] = None
    cached: bool = False


def make_sdk_client():
    try:
        import anthropic

    except ImportError as error:
        raise LLMUnavailable(
            "The 'anthropic' package is not installed: pip install -r requirements.txt"
        ) from error

    return anthropic.Anthropic(timeout=60.0, max_retries=2)


def _cache_key(request):
    return hashlib.sha256(
        json.dumps(request, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


class LLMClient:

    def __init__(self, state_conn, guard, sdk_client=None, prices=None, models=None):
        self.conn = state_conn
        self.guard = guard
        self._sdk = sdk_client
        self.prices = prices if prices is not None else pricing.load_prices()
        self.models = models or config.MODELS

    # ------------------------------------------------------------------ helpers

    def _model_id(self, model):
        return self.models.get(model, model)

    def _log(self, purpose, model_id, status, usage=None, cost=0.0, request_id=None,
             question_id=None, error=None):
        usage = usage or {}

        state_db.log_usage(
            self.conn, PROVIDER, model_id, purpose,
            input_tokens=usage.get("input", 0),
            output_tokens=usage.get("output", 0),
            cache_creation_tokens=usage.get("cache_creation", 0),
            cache_read_tokens=usage.get("cache_read", 0),
            cost_usd=cost, request_id=request_id, question_id=question_id,
            status=status, error=error,
        )

    def _worst_case(self, model_id, system, prompt, schema, max_tokens):
        chars = len(system or "") + len(prompt) + (len(json.dumps(schema)) if schema else 0)

        try:
            return pricing.worst_case_cost(model_id, chars, max_tokens, prices=self.prices)

        except pricing.UnknownModel as error:
            raise LLMError(str(error)) from error

    def estimate(self, *, model, prompt, system="", max_tokens, schema=None):
        """The worst-case cost of a call, without making it or logging it."""

        return self._worst_case(self._model_id(model), system, prompt, schema, max_tokens)

    # ----------------------------------------------------------------- complete

    def complete(
        self,
        *,
        purpose,
        prompt,
        system=None,
        schema=None,
        model="bulk",
        max_tokens=600,
        effort="low",
        use_cache=True,
        cache_system=False,
        question_id=None,
    ):
        model_id = self._model_id(model)

        output_config = {"effort": effort}

        if schema:
            output_config["format"] = {"type": "json_schema", "schema": schema}

        request = {
            "model": model_id,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
            "output_config": output_config,
        }

        if system:
            request["system"] = (
                [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
                if cache_system
                else system
            )

        key = _cache_key(request)

        # 1. cache
        if use_cache:
            cached = state_db.cache_get(self.conn, key)

            if cached is not None:
                self._log(purpose, model_id, "cache_hit", question_id=question_id)

                return LLMResult(
                    text=cached["text"], data=cached["data"], model=model_id,
                    purpose=purpose, cached=True,
                )

        # 2. budget (before any network traffic)
        try:
            projected = self._worst_case(model_id, system, prompt, schema, max_tokens)
            self.guard.check(purpose, projected)

        except BudgetExceeded as error:
            self._log(purpose, model_id, "refused", question_id=question_id, error=str(error))
            raise

        # 3. the call
        if self._sdk is None:
            self._sdk = make_sdk_client()

        response = self._call(request, purpose, model_id, question_id)

        # 4. exact usage and cost
        usage = {
            "input": response.usage.input_tokens or 0,
            "output": response.usage.output_tokens or 0,
            "cache_read": getattr(response.usage, "cache_read_input_tokens", 0) or 0,
            "cache_creation": getattr(response.usage, "cache_creation_input_tokens", 0) or 0,
        }

        cost = pricing.estimate_cost(
            model_id, usage["input"], usage["output"],
            cache_read_tokens=usage["cache_read"],
            cache_creation_tokens=usage["cache_creation"],
            prices=self.prices,
        )

        request_id = getattr(response, "_request_id", None) or getattr(response, "id", None)
        stop = response.stop_reason

        self._log(
            purpose, model_id, "ok" if stop == "end_turn" else str(stop),
            usage=usage, cost=cost, request_id=request_id, question_id=question_id,
        )

        # 5. unusable output
        if stop == "refusal":
            raise LLMRefusal("The model declined this request.")

        if stop != "end_turn":
            raise LLMBadOutput(f"No usable output (stop_reason: {stop}).")

        text = "".join(b.text for b in response.content if getattr(b, "type", None) == "text")

        data = None

        if schema:
            try:
                data = json.loads(text)

            except ValueError as error:
                raise LLMBadOutput("The model's reply was not valid JSON.") from error

            problems = schema_module.validate(data, schema)

            if problems:
                raise LLMBadOutput("The reply broke the schema: " + "; ".join(problems[:3]))

        if use_cache:
            state_db.cache_put(self.conn, key, model_id, purpose, {"text": text, "data": data})

        return LLMResult(
            text=text, data=data, model=model_id, purpose=purpose,
            input_tokens=usage["input"], output_tokens=usage["output"],
            cache_read_tokens=usage["cache_read"], cache_creation_tokens=usage["cache_creation"],
            cost_usd=cost, request_id=request_id, stop_reason=stop,
        )

    def _call(self, request, purpose, model_id, question_id):
        import anthropic

        try:
            return self._sdk.messages.create(**request)

        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as error:
            problem = LLMUnavailable(
                "The Anthropic API rejected the credentials. Check ANTHROPIC_API_KEY."
            )
            problem.__cause__ = error

        except anthropic.APIConnectionError as error:
            problem = LLMUnavailable("Could not reach the Anthropic API (network problem).")
            problem.__cause__ = error

        except anthropic.RateLimitError as error:
            problem = LLMError("The Anthropic API is rate limiting requests; try again shortly.")
            problem.__cause__ = error

        except anthropic.BadRequestError as error:
            problem = LLMError(f"The Anthropic API rejected the request: {error.message}")
            problem.__cause__ = error

        except anthropic.APIStatusError as error:
            problem = LLMError(f"The Anthropic API returned an error ({error.status_code}).")
            problem.__cause__ = error

        except TypeError as error:
            if "authentication method" not in str(error):
                raise

            problem = LLMUnavailable(NO_CREDENTIALS)
            problem.__cause__ = error

        self._log(purpose, model_id, "error", question_id=question_id, error=str(problem))

        raise problem
