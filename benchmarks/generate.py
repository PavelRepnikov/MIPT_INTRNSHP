"""One initial DeepSeek proposal per task, with no simulator results or retries."""

import argparse
import http.client
import json
import time
from pathlib import Path

from evaluator.prompts import policy_prompt
from evaluator.recording import write_json
from evaluator.sandbox import identifier

from .audit import TASKS

INSTRUCTIONS = """Produce one self-contained robot control program as raw Python, without
Markdown fences, examples or narration. Define separate functions named perceive,
grasp, transport and place, called as appropriate by act(obs). Use a persistent
phase variable and bounded waypoint durations. Track progress with the available
sensors. Use robot.move for Cartesian motion. Keep computation small. You have
10 seconds of CPU time total across the entire episode, and 512 MiB of address
space. Never read or write files or use external libraries."""


def request_body(task):
    return {
        "model": "deepseek-flash",
        "thinking": {"type": "disabled"},
        "temperature": 0.2,
        "max_tokens": 6000,
        "stream": False,
        "messages": [
            {"role": "system", "content": INSTRUCTIONS},
            {"role": "user", "content": policy_prompt(task)},
        ],
    }


def _token(path):
    # Read a literal value, never evaluate shell syntax or export it to children.
    for line in path.read_text().splitlines():
        key, _, value = line.partition("=")
        if key.strip() == "DEEPSEEK_API_KEY":
            value = value.strip().strip("'").strip('"')
            if value and value.isascii() and value.isprintable():
                return value
    raise ValueError("Set DEEPSEEK_API_KEY in the local .env file")


def _complete(body):
    key = _token(Path(__file__).resolve().parents[1] / ".env")
    conn = http.client.HTTPSConnection("api.deepseek.com", timeout=180)
    try:
        conn.request(
            "POST",
            "/chat/completions",
            json.dumps(body).encode(),
            {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        )
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"DeepSeek returned HTTP {response.status}")
        return json.load(response)
    finally:
        conn.close()


def generate(task, folder):
    body = request_body(task)
    path = folder / f"{task}.json"
    if path.exists():
        raise FileExistsError(path)
    started = time.perf_counter()
    result = _complete(body)
    elapsed = time.perf_counter() - started
    choice = result["choices"][0]
    content = choice["message"]["content"].strip()
    lines = content.splitlines()
    if len(lines) >= 2 and lines[0].lower() in {"```", "```python", "```py"} and lines[-1] == "```":
        content = "\n".join(lines[1:-1])
    source = (content + "\n").encode()
    # Treat output as opaque bytes. Only the isolated worker compiles it.
    usage = result["usage"]
    record = {
        "model": result["model"],
        "finish_reason": choice["finish_reason"],
        "elapsed_s": elapsed,
        "tokens": {k: usage[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")},
        "policy": identifier(source),
    }
    write_json(path, {"request": body, "generation": record, "source": source.decode()})
    print(
        f"{task} {record['finish_reason']} {usage['total_tokens']} tokens in {elapsed:.1f}s",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tasks", choices=TASKS, nargs="+", default=TASKS)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    for task in args.tasks:
        generate(task, args.output)


if __name__ == "__main__":
    main()
