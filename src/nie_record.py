"""Record what the two clients send to a model. A local server plays the model, so no key is needed and nothing leaves the computer.

python src/nie_record.py        writes config/vibe_request.txt, config/vibe_request_short.txt and config/claude_request.txt
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import nie_models as M

ROOT = Path(__file__).resolve().parents[1]
# Everything that Vibe 3.2.8 lets a user switch off.
SHORT = ("include_commit_signature = false\ninclude_project_context = false\nenable_background_processes = false\n"
         "enable_subagents = false\ndisabled_skills = [\"*\"]\n")


class StandIn:
    """Answers the first requests with the given tool calls and every later one with a fixed text; keeps all chat requests."""

    def __init__(self, calls: list[dict] | None = None):
        requests, calls = [], list(calls or [])
        self.requests = requests

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, code: int, kind: str, body: str):
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.end_headers()
                self.wfile.write(body.encode())

            def do_GET(self):
                self.reply(404, "application/json", "{}")

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if "chat/completions" not in self.path:              # Claude Code gets an error and stops, which is enough here
                    if "messages" in body:
                        requests.append(body)
                    self.reply(400, "application/json", '{"type":"error","error":{"type":"invalid_request_error","message":"recorded"}}')
                    return
                requests.append(body)
                delta, end = {"role": "assistant", "content": "ok"}, "stop"
                if calls:
                    call, end = calls.pop(0), "tool_calls"
                    delta = {"role": "assistant", "content": "", "tool_calls": [{"index": 0, "id": f"standin{len(requests):02d}", "type": "function",
                             "function": {"name": call["name"], "arguments": json.dumps(call["arguments"])}}]}
                chunk = {"id": "x", "object": "chat.completion.chunk", "created": 1, "model": body["model"],
                         "choices": [{"index": 0, "delta": delta, "finish_reason": end}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
                self.reply(200, "text/event-stream", f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


def vibe(model: str, extra: str = "", calls: list[dict] | None = None, prompt: str = "Say ok.") -> list[dict]:
    """The chat requests of one Vibe conversation with the settings of the study."""
    stand_in = StandIn(calls)
    config = extra + (ROOT / "config/vibe.toml").read_text(encoding="utf-8")
    config = config.replace("https://api.mistral.ai/v1", stand_in.url + "/v1").replace('"MISTRAL_API_KEY"', '"NIE_STAND_IN_KEY"')
    os.environ["NIE_STAND_IN_KEY"] = "none"
    with tempfile.TemporaryDirectory(prefix="nie-record-", ignore_cleanup_errors=True) as home:
        (Path(home) / "config.toml").write_text(config, encoding="utf-8")
        M.call_vibe(M.MODELS[model]["id"], prompt, 100, Path(home))
    return stand_in.requests


def claude(prompt: str = "Say ok.") -> dict:
    """The request that Claude Code sends with the settings of the study (signed in with a key instead of an account)."""
    stand_in = StandIn()
    with tempfile.TemporaryDirectory(prefix="nie-record-", ignore_cleanup_errors=True) as tmp:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
        env |= {"ANTHROPIC_BASE_URL": stand_in.url, "ANTHROPIC_API_KEY": "none", "CLAUDE_CONFIG_DIR": str(Path(tmp) / "settings")}
        subprocess.run([shutil.which("claude") or "claude", *M.claude_arguments(M.MODELS["haiku"]["id"], M.SYSTEM)],
                       input=prompt.encode(), env=env, cwd=tmp, capture_output=True, timeout=120)
    return next(r for r in stand_in.requests if r.get("system"))


def mask(text: str) -> str:
    """Local paths carry the name of the user account."""
    text = re.sub(r"[A-Za-z]:[\\/][^\s<]*?[\\/]Temp[\\/]nie-[^\\/\s<]+", r"C:\\Temp\\nie", text)
    return re.sub(r"/[a-z]/[^\s<]*?/Temp/nie-[^/\s<]+", "/c/Temp/nie", text)


if __name__ == "__main__":
    for name, extra in (("vibe_request", ""), ("vibe_request_short", SHORT)):
        texts = {}
        for model in ("mistral", "deepseek"):
            body, = vibe(model, extra)
            texts[model] = mask(body["messages"][0]["content"])
            print(name, model, {k: v for k, v in body.items() if k not in ("messages", "metadata")}, "messages:", [m["role"] for m in body["messages"]],
                  "words of system text:", len(texts[model].split()))
        if texts["mistral"] != texts["deepseek"]:
            sys.exit("the two models get different texts")
        (ROOT / f"config/{name}.txt").write_text(texts["mistral"].rstrip() + "\n", encoding="utf-8", newline="\n")
    body = claude()
    show = lambda content: content if isinstance(content, str) else "\n".join(part["text"] for part in content)
    parts = [f"[system]\n{show(body['system'])}"] + [f"[{m['role']}]\n{show(m['content'])}" for m in body["messages"]]
    print("claude_request", {k: v for k, v in body.items() if k not in ("messages", "system", "metadata")})
    (ROOT / "config/claude_request.txt").write_text(mask("\n\n".join(parts)).rstrip() + "\n", encoding="utf-8", newline="\n")
