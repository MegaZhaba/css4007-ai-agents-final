"""Tests for the Ollama adapter. A local HTTP server stands in for Ollama."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from studypath import __main__ as cli
from studypath import ollama
from studypath.llm import AnthropicClient, LLMError
from studypath.ollama import OllamaClient, to_ollama_messages


@pytest.fixture
def server():
    """Returns the prepared (status, body) and records the requests."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            httpd.requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            status, body = httpd.reply
            self.send_response(status)
            self.end_headers()
            self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    httpd.requests = []
    httpd.url = f"http://127.0.0.1:{httpd.server_port}"
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()


def answer(content="", tool_calls=None, **extra):
    message = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = [{"function": {"name": n, "arguments": a}} for n, a in tool_calls]
    return {"model": "qwen3:8b", "message": message, "done_reason": "stop",
            "prompt_eval_count": 100, "eval_count": 20, **extra}


USER = [{"role": "user", "content": "hi"}]


def test_tool_calls_and_usage_are_mapped(server):
    server.reply = 200, answer(tool_calls=[("search_courses", {"query": "AI"}), ("search_courses", {})])
    tool = {"name": "search_courses", "description": "Search", "input_schema": {"type": "object"}}

    response = OllamaClient("qwen3:8b", base_url=server.url).complete(USER, system="Be brief.", tools=[tool])

    assert [(c.name, c.arguments) for c in response.tool_calls] == [("search_courses", {"query": "AI"}), ("search_courses", {})]
    assert len({c.id for c in response.tool_calls}) == 2
    assert (response.stop_reason, response.input_tokens, response.output_tokens) == ("tool_use", 100, 20)
    sent = server.requests[0]
    assert sent["messages"][0] == {"role": "system", "content": "Be brief."}
    assert sent["tools"][0]["function"]["parameters"] == {"type": "object"}
    assert sent["stream"] is False and "format" not in sent


def test_json_schema_is_sent_as_the_format(server):
    server.reply = 200, answer("{}")

    response = OllamaClient(base_url=server.url).complete(USER, json_schema={"type": "object"})

    assert response.text == "{}" and response.stop_reason == "end_turn"
    assert server.requests[0]["format"] == {"type": "object"}


def test_agent_messages_are_translated():
    messages = [
        {"role": "user", "content": "goal"},
        {"role": "assistant", "content": [{"type": "text", "text": "Let me look."},
                                          {"type": "tool_use", "id": "a", "name": "search_courses", "input": {"query": "x"}},
                                          {"type": "tool_use", "id": "b", "name": "validate_plan", "input": {}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "a", "content": "A"},
                                     {"type": "tool_result", "tool_use_id": "b", "content": "B", "is_error": True}]},
    ]

    assert to_ollama_messages(messages) == [
        {"role": "user", "content": "goal"},
        {"role": "assistant", "content": "Let me look.", "tool_calls": [
            {"function": {"name": "search_courses", "arguments": {"query": "x"}}},
            {"function": {"name": "validate_plan", "arguments": {}}}]},
        {"role": "tool", "tool_name": "search_courses", "content": "A"},
        {"role": "tool", "tool_name": "validate_plan", "content": "B"},
    ]


@pytest.mark.parametrize(
    "reply, message",
    [
        ((404, {"error": "model not found"}), "ollama pull qwen3:8b"),
        ((500, {"error": "boom"}), "Ollama error 500"),
        ((200, b"not json"), "unexpected answer"),
        ((200, {"error": "x"}), "unexpected answer"),
        ((200, answer("cut", done_reason="length")), "cut off"),
        ((200, answer("x", prompt_eval_count=ollama.CONTEXT_TOKENS)), "too long"),
    ],
)
def test_failures_become_llm_errors(server, reply, message):
    server.reply = reply

    with pytest.raises(LLMError, match=message):
        OllamaClient("qwen3:8b", base_url=server.url).complete(USER)


def test_server_that_is_not_running():
    with pytest.raises(LLMError, match="Start the Ollama app"):
        OllamaClient(base_url="http://127.0.0.1:9").complete(USER)


def test_slow_model_is_reported_as_a_timeout(monkeypatch):
    def slow(*args, **kwargs):
        raise TimeoutError

    monkeypatch.setattr(ollama.urllib.request, "urlopen", slow)
    with pytest.raises(LLMError, match="did not answer in"):
        OllamaClient().complete(USER)


def test_provider_comes_from_the_environment(monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setenv("LLM_API_KEY", "test")
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    assert isinstance(cli.create_client(), OllamaClient)
    monkeypatch.setenv("LLM_PROVIDER", "")
    assert isinstance(cli.create_client(), AnthropicClient)
    monkeypatch.setenv("LLM_PROVIDER", "other")
    with pytest.raises(LLMError, match="Unknown LLM_PROVIDER"):
        cli.create_client()
