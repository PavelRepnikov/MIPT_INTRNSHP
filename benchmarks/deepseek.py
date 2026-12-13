"""Shared non-streaming DeepSeek client. Keep credentials local to the caller."""

import http.client
import json
from pathlib import Path

ENV = Path(__file__).resolve().parents[1] / ".env"


def token(path=ENV):
    # Read a literal value, never evaluate shell syntax or export it to children.
    for line in path.read_text().splitlines():
        key, _, value = line.partition("=")
        if key.strip() == "DEEPSEEK_API_KEY":
            value = value.strip().strip("'").strip('"')
            if value and value.isascii() and value.isprintable():
                return value
    raise ValueError("Set DEEPSEEK_API_KEY in the local .env file")


def complete(body):
    key = token()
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
