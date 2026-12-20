"""Bounded Groq requests used by the interactive pipeline."""

import json
import os
import re
import time
from collections import defaultdict, deque
from threading import Lock

from groq import APIConnectionError, APIStatusError, Groq

TEXT_MODEL = "openai/gpt-oss-120b"
VISION_MODEL = "meta-llama/llama-4-maverick-17b-128e-instruct"
SCHEMA_MODELS = {"openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3.8-27b", "meta-models/muse-spark-open"}


class AIUnavailable(RuntimeError):
    """An error safe to display without exposing request data."""


def text_model():
    return os.environ.get("GROQ_TEXT_MODEL") or TEXT_MODEL


def vision_model():
    return os.environ.get("GROQ_VISION_MODEL") or VISION_MODEL


class RateBudget:
    def __init__(self):
        self.requests = defaultdict(deque)
        self.cooldowns = {}
        self.lock = Lock()

    def reserve(self, model, tokens, tpm=8000, rpm=10):
        with self.lock:
            now = time.monotonic()
            history = self.requests[model]
            while history and history[0][0] <= now - 60:
                history.popleft()
            cooldown = self.cooldowns.get(model, 0) - now
            if cooldown > 0:
                raise AIUnavailable(f"Groq is rate limited. Retry in about {int(cooldown) + 1} seconds.")
            if tokens > tpm:
                raise AIUnavailable("This request exceeds the token budget. Ask about fewer batches or a narrower topic.")
            if len(history) >= rpm or sum(amount for _, amount in history) + tokens > tpm:
                wait = max(1, int(60 - (now - history[0][0])) + 1)
                raise AIUnavailable(f"The local request budget is busy. Retry in about {wait} seconds.")
            history.append((now, tokens))

    def defer(self, model, wait):
        with self.lock:
            self.cooldowns[model] = max(self.cooldowns.get(model, 0), time.monotonic() + wait)


BUDGET = RateBudget()


class AIClient:
    def __init__(self, api_key=None):
        self.api_key = api_key or os.environ.get("GROQ_API_KEY")

    def complete(self, instruction, evidence, *, model=None, image_url=None, image_tokens=0,
                 completion=850, response_format=None):
        if not self.api_key:
            raise AIUnavailable("Groq is unavailable. Set GROQ_API_KEY in the project environment to enable AI.")
        model = model or text_model()
        prompt = json.dumps(evidence, ensure_ascii=False, separators=(",", ":"), default=str)
        format_bytes = len(json.dumps(response_format).encode()) if response_format else 0
        tokens = len(instruction.encode()) + len(prompt.encode()) + format_bytes + 200 + completion + image_tokens
        if tokens > 7600:
            raise AIUnavailable("Selected evidence exceeds the request budget. Narrow the question or choose fewer batches.")
        BUDGET.reserve(model, tokens)
        content = prompt if not image_url else [
            {"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": image_url}},
        ]
        messages = [{"role": "system", "content": instruction}, {"role": "user", "content": content}]
        options = {"response_format": response_format} if response_format else {}
        if model.startswith("openai/gpt-oss"):
            options["reasoning_effort"] = "low"
        elif image_url and model == "qwen/qwen3.8-27b":
            options["reasoning_effort"] = "none"
        try:
            with Groq(api_key=self.api_key, max_retries=0, timeout=25) as client:
                result = client.chat.completions.create(
                    model=model, messages=messages, temperature=0.2, max_completion_tokens=completion, **options
                )
        except APIConnectionError:
            raise AIUnavailable("Groq timed out or could not be reached. Retry when the connection is available.") from None
        except APIStatusError as exc:
            if exc.status_code == 429:
                try:
                    wait = max(1, float(exc.response.headers.get("retry-after", "60")))
                except ValueError:
                    wait = 60
                BUDGET.defer(model, wait)
                raise AIUnavailable("Groq reached a rate limit. Wait before retrying this analysis.") from None
            message = {
                400: "Groq rejected the request or model configuration.",
                401: "Groq could not authenticate. Check GROQ_API_KEY in the environment.",
                403: "The Groq account does not have permission to use this model.",
                404: "The configured Groq model is unavailable.",
                413: "Groq rejected the request size. Narrow the question or choose fewer batches.",
            }.get(exc.status_code, "Groq could not complete the request. Retry later.")
            raise AIUnavailable(message) from None
        if not result.choices:
            raise AIUnavailable("Groq returned an empty response. Retry this analysis.")
        choice = result.choices[0]
        answer = (choice.message.content or "").strip()
        if not answer or choice.finish_reason == "length":
            raise AIUnavailable("Groq returned an incomplete response. Retry this analysis.")
        return answer

    def structured(self, instruction, evidence, fields, *, choices=None, **kwargs):
        choices = choices or {}
        model = kwargs.pop("model", None) or text_model()
        if model in SCHEMA_MODELS:
            properties = {field: {"type": "string", **({"enum": choices[field]} if field in choices else {})}
                          for field in fields}
            response_format = {
                "type": "json_schema",
                "json_schema": {
                    "name": "quality_findings", "strict": True,
                    "schema": {"type": "object", "properties": properties, "required": list(fields),
                               "additionalProperties": False},
                },
            }
            instruction += " Return the requested findings as a JSON object. Use Unknown for unavailable descriptive fields."
        else:
            response_format = None
            schema = {field: choices.get(field, "string") for field in fields}
            instruction += f" Return only a JSON object with these required fields: {json.dumps(schema)}."
        raw = self.complete(instruction, evidence, model=model, response_format=response_format, **kwargs)
        raw = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw, flags=re.I)
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError
            validated = {}
            for field in fields:
                value = data[field]
                if not isinstance(value, str) or not value.strip():
                    raise ValueError
                value = value.strip()
                if field in choices:
                    valid = {choice.casefold(): choice for choice in choices[field]}
                    value = valid[value.casefold()]
                validated[field] = value
            return validated
        except (KeyError, ValueError, TypeError):
            raise AIUnavailable("Groq returned invalid or incomplete structured findings. Retry this analysis.") from None
