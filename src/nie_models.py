"""Send prompts to the three models through their command line clients.

Each call is a fresh conversation without tools, web access, personal settings or memory.
Answers are appended to a JSONL file, so an interrupted run can be resumed.
"""
from __future__ import annotations

import functools
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SYSTEM = "You are a helpful research assistant. No tools, files or web access are available in this conversation. Answer directly in one message."
# "id" is what the client is called with; for Vibe it is an alias that config/vibe.toml maps to "served_as".
MODELS = {
    "haiku": {"client": "claude", "id": "claude-haiku-5-5", "served_as": "claude-haiku-5-5", "name": "Claude Haiku 5.5"},
    "mistral": {"client": "vibe", "id": "mistral-5-flash (vibe)", "served_as": "mistral-5-0-flash", "name": "Mistral 5 Flash"},
    "deepseek": {"client": "vibe", "id": "deepseek-v4.1 (vibe)", "served_as": "deepseek-v4-1-flash-1017", "name": "DeepSeek V4.1 Flash"},
}


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


@functools.lru_cache(maxsize=1)
def claude_version() -> str:
    done = subprocess.run([shutil.which("claude") or "claude", "--version"], capture_output=True, text=True, timeout=60)
    return done.stdout.strip()


def claude_arguments(model: str, system: str) -> list[str]:
    return ["-p", "--model", model, "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence",
            "--output-format", "json", "--system-prompt", system, "--tools", ""]


def call_claude(model: str, prompt: str, limit: int, system: str = SYSTEM) -> dict:
    with tempfile.TemporaryDirectory(prefix="nie-", ignore_cleanup_errors=True) as tmp:
        command = [shutil.which("claude") or "claude", *claude_arguments(model, system)]
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTHROPIC"))}
        proc = subprocess.run(command, input=prompt.encode(), env=env, cwd=tmp, capture_output=True, timeout=limit)
        try:
            event = json.loads(proc.stdout.decode("utf-8", "replace"))
            event = event[-1] if isinstance(event, list) else event
        except ValueError:
            return {"text": "", "error": proc.stderr.decode("utf-8", "replace")[-400:] or "no output"}
        text = event.get("result") or ""
        usage = event.get("usage") or {}
        return {"text": text, "error": text or "error" if event.get("is_error") else "",
                "cost_usd": event.get("total_cost_usd"), "output_tokens": usage.get("output_tokens"),
                "served_by": f"{claude_version()} {','.join(event.get('modelUsage') or {})}", "turns": event.get("num_turns")}


def call_vibe(model: str, prompt: str, limit: int, home: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="nie-", ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        (tmp / "work").mkdir()
        (tmp / "prompt.txt").write_text(prompt, encoding="utf-8")
        (tmp / "system.txt").write_text(SYSTEM, encoding="utf-8")
        command = [shutil.which("vibe") or "vibe", "--prompt-file", str(tmp / "prompt.txt"), "--model", model,
                   "--thinking", "low", "--workdir", str(tmp / "work"), "--trust", "--output", "text",
                   "--output-dir", str(tmp / "out"), "--time-limit", str(limit), "--max-turns", "2",
                   "--system-prompt-file", str(tmp / "system.txt"), "--enabled-tools", "none"]
        env = dict(os.environ, VIBE_HOME=str(home), PYTHONUTF8="1")
        proc = subprocess.run(command, env=env, capture_output=True, timeout=limit + 60, stdin=subprocess.DEVNULL)
        export = {}
        if (tmp / "out/export.json").exists():
            export = json.loads((tmp / "out/export.json").read_text(encoding="utf-8"))
        return {"text": _decode(proc.stdout).strip(),
                "error": "" if proc.returncode == 0 else _decode(proc.stderr)[-400:] or f"exit {proc.returncode}",
                "cost_usd": export.get("cost_usd"), "output_tokens": (export.get("usage") or {}).get("output_tokens"),
                "served_by": f"vibe {export.get('vibe_version') or export.get('version') or ''} {model}", "turns": export.get("steps")}


def run(jobs: list[dict], out: Path, vibe_config: Path, workers: int = 8, limit: int = 240, claude_system: str = SYSTEM) -> None:
    """jobs: dicts with key, model (a key of MODELS) and prompt. Finished keys are skipped."""
    done = set()
    if out.exists():
        done = {r["key"] for r in map(json.loads, out.read_text(encoding="utf-8").splitlines()) if not r["error"]}
    todo = [j for j in jobs if j["key"] not in done]
    print(f"{len(done)} done, {len(todo)} to run", flush=True)
    env_file = Path.home() / ".vibe/.env"
    if env_file.exists() and "MISTRAL_API_KEY" not in os.environ:
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("MISTRAL_API_KEY="):
                os.environ["MISTRAL_API_KEY"] = line.split("=", 1)[1].strip().strip("'\"")
    root = Path(tempfile.mkdtemp(prefix="nie-homes-"))
    homes: queue.Queue[Path] = queue.Queue()
    for i in range(workers):
        home = root / f"h{i}"
        home.mkdir()
        shutil.copy(vibe_config, home / "config.toml")
        homes.put(home)
    lock, count = threading.Lock(), [0, 0]
    stop = threading.Event()

    def work(job: dict) -> None:
        if stop.is_set():
            return
        spec, record = MODELS[job["model"]], {}
        for attempt in range(3):
            started = time.time()
            try:
                if spec["client"] == "claude":
                    record = call_claude(spec["id"], job["prompt"], limit, claude_system)
                else:
                    home = homes.get()
                    try:
                        record = call_vibe(spec["id"], job["prompt"], limit, home)
                    finally:
                        homes.put(home)
            except subprocess.TimeoutExpired:
                record = {"text": "", "error": "timeout"}
            record["seconds"] = round(time.time() - started, 1)
            if record["text"] and not record["error"]:
                break
            if "usage is used up" in record["error"]:
                stop.set()
                break
            time.sleep(4 * (attempt + 1))
        meta = {k: v for k, v in job.items() if k != "prompt"}
        record = {**meta, **record, "attempts": attempt + 1, "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        with lock:
            with out.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            count[0] += 1
            count[1] += bool(record["error"])
            if count[0] % 50 == 0 or record["error"]:
                print(f"{count[0]}/{len(todo)} errors={count[1]} {job['key']} {record['error'][-160:]}", flush=True)

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(work, todo))
    shutil.rmtree(root, ignore_errors=True)
    print(f"finished: {count[0]} calls, {count[1]} errors" + (", stopped at the usage limit" if stop.is_set() else ""), flush=True)
