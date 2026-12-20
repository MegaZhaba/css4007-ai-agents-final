"""Adapter for a local model served by Ollama (https://ollama.com).

It implements the same LLMClient interface as AnthropicClient, so the agent
does not know which provider it uses. No API key and no internet are needed.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any

from .llm import LLMError, LLMResponse, ToolCall

DEFAULT_OLLAMA_MODEL = "qwen3:8b"
OLLAMA_URL = "http://127.0.0.1:11434"
CONTEXT_TOKENS = 16384
MAX_ANSWER_TOKENS = 2000
TIMEOUT_SECONDS = 120

# qwen3:8b sometimes writes a tool call into its text instead of the tool_calls field.
TEXT_CALL = re.compile(r"<(function_call|tool_call)>(.*?)</\1>", re.DOTALL)


class OllamaClient:
    def __init__(self, model: str | None = None, *, base_url: str = OLLAMA_URL):
        self.model = model or os.environ.get("LLM_MODEL") or DEFAULT_OLLAMA_MODEL
        self._url = f"{base_url}/api/chat"

    def complete(self, messages, *, system=None, tools=None, json_schema=None) -> LLMResponse:
        chat = [{"role": "system", "content": system}] if system else []
        request: dict[str, Any] = {
            "model": self.model,
            "messages": chat + to_ollama_messages(messages),
            "stream": False,
            # With thinking on, qwen3:8b sometimes thought for more than 5 minutes in one step.
            "think": False,
            "options": {"temperature": 0, "num_ctx": CONTEXT_TOKENS, "num_predict": MAX_ANSWER_TOKENS},
        }
        if tools:
            request["tools"] = [
                {"type": "function", "function": {
                    "name": t["name"], "description": t["description"], "parameters": t["input_schema"],
                }}
                for t in tools
            ]
        if json_schema is not None:
            request["format"] = json_schema

        data = self._post(request)
        message = data.get("message")
        if not isinstance(message, dict):
            raise LLMError("The local model returned an unexpected answer.")
        used = data.get("prompt_eval_count", 0) + data.get("eval_count", 0)
        # Ollama drops the oldest text without an error when the context is full.
        if used >= CONTEXT_TOKENS:
            raise LLMError("The conversation is too long for the local model.")
        if data.get("done_reason") == "length":
            raise LLMError("The model answer was cut off at the token limit.")
        text = message.get("content") or ""
        functions = [c["function"] for c in message.get("tool_calls") or []]
        if tools and not functions:
            functions = _calls_in_text(text)
            if functions:
                text = TEXT_CALL.sub("", text).strip()
        calls = [
            ToolCall(id=f"call_{len(messages)}_{i}", name=f["name"], arguments=f.get("arguments"))
            for i, f in enumerate(functions)
        ]
        return LLMResponse(
            text=text,
            tool_calls=calls,
            stop_reason="tool_use" if calls else "end_turn",
            model=data.get("model", self.model),
            input_tokens=data.get("prompt_eval_count", 0),
            output_tokens=data.get("eval_count", 0),
        )

    def _post(self, body: dict) -> dict:
        request = urllib.request.Request(
            self._url, json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                return json.load(response)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise LLMError(f"Model {self.model!r} is not installed. Run: ollama pull {self.model}") from e
            raise LLMError(f"Ollama error {e.code}: {e.read()[:200].decode(errors='replace')}", retryable=e.code >= 500) from e
        except json.JSONDecodeError as e:
            raise LLMError("The local model returned an unexpected answer.") from e
        except TimeoutError as e:
            raise LLMError(f"The local model did not answer in {TIMEOUT_SECONDS} seconds.", retryable=True) from e
        except OSError as e:  # for example: connection refused
            raise LLMError("Could not reach Ollama. Start the Ollama app and try again.", retryable=True) from e


def _calls_in_text(text: str) -> list[dict]:
    """Tool calls that the model wrote as text. The toolbox still checks every one of them."""
    found = []
    for match in TEXT_CALL.finditer(text):
        try:
            call = json.loads(match[2])
        except json.JSONDecodeError:
            continue
        if isinstance(call, dict) and isinstance(call.get("name"), str):
            found.append(call)
    return found


def to_ollama_messages(messages: list[dict]) -> list[dict]:
    """Translate the agent's message blocks (text, tool_use, tool_result) to Ollama's chat format."""
    result: list[dict] = []
    tool_names: dict[str, str] = {}
    for message in messages:
        content = message["content"]
        if isinstance(content, str):
            result.append({"role": message["role"], "content": content})
        elif message["role"] == "assistant":
            calls = [b for b in content if b["type"] == "tool_use"]
            tool_names.update({b["id"]: b["name"] for b in calls})
            result.append({
                "role": "assistant",
                "content": "".join(b["text"] for b in content if b["type"] == "text"),
                "tool_calls": [{"function": {"name": b["name"], "arguments": b["input"]}} for b in calls],
            })
        else:
            result += [
                {"role": "tool", "tool_name": tool_names[b["tool_use_id"]], "content": b["content"]} for b in content
            ]
    return result
