"""Streaming, schema-constrained client for llama-server."""

import json
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


class LLM:
    def __init__(self, base_url: str, api_key: str, thinking: bool, read_timeout: float):
        self.thinking = thinking
        self.client = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx.Timeout(30, read=read_timeout),
            trust_env=False,
        )
        self.last_timings: dict = {}

    def chat(
        self, system: str, user: str, schema: dict | None, max_tokens: int, temperature: float = 0.2
    ) -> str:
        body = {
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
            "chat_template_kwargs": {"enable_thinking": self.thinking},
        }
        if schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "reply", "strict": True, "schema": schema},
            }
        parts: list[str] = []
        finish = None
        try:
            with self.client.stream("POST", "/v1/chat/completions", json=body) as response:
                if response.status_code != 200:
                    response.read()
                    raise LLMError(f"HTTP {response.status_code}: {response.text[:500]}")
                for line in response.iter_lines():
                    if not line.startswith("data: ") or line == "data: [DONE]":
                        continue
                    event = json.loads(line[6:])
                    if "error" in event:
                        raise LLMError(str(event["error"])[:500])
                    self.last_timings = event.get("timings", self.last_timings)
                    for choice in event.get("choices", []):
                        parts.append(choice.get("delta", {}).get("content") or "")
                        finish = choice.get("finish_reason") or finish
        except httpx.HTTPError as exc:
            raise LLMError(f"model server request failed: {exc!r}") from exc
        if finish is None:
            raise LLMError("model stream ended early")
        if finish == "length":
            raise Truncated(f"reply exceeded {max_tokens} tokens")
        return "".join(parts)

    def json(self, system: str, user: str, model: type[T], max_tokens: int = 2048) -> T:
        """Ask for a reply matching `model`. Retries with more room or more randomness."""
        schema = model.model_json_schema()
        error: Exception | None = None
        for attempt in range(3):
            try:
                text = self.chat(system, user, schema, max_tokens, 0.2 + 0.2 * attempt)
                return model.model_validate_json(text)
            except Truncated as exc:
                error, max_tokens = exc, int(max_tokens * 1.5)
            except ValidationError as exc:
                error = exc
        raise LLMError(f"no valid {model.__name__} after 3 attempts: {error}")


class Truncated(LLMError):
    pass
