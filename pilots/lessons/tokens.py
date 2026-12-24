"""Pin the public tokenizer separately from the original evaluator's dependency lock."""

from functools import lru_cache

from discovery import design as d
from discovery.design import check
from experiments import records

REVISION = "314113f8a7dadb388215396ba5fbee2c610a04d6"
URL = f"https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/resolve/{REVISION}/tokenizer.json"
DIGEST = "c90dfa01249db1be4245780a052ede752e1361c612ac6d08e2bdada7d599476b"
VERSION = "0.23.3"
PATH = d.PROJECT / "runs/lessons-tools/DeepSeek-V4.1-Flash/tokenizer.json"
LIMIT = 24000
# Empirical framing overhead on the 60 original two-message requests.
FRAMING = 5


@lru_cache(maxsize=1)
def tokenizer():
    import tokenizers

    check(tokenizers.__version__ == VERSION, "pinned tokenizer library")
    check(PATH.is_file() and records.file_hash(PATH) == DIGEST, "pinned Flash vocabulary")
    return tokenizers.Tokenizer.from_file(str(PATH))


def size(text):
    return len(tokenizer().encode(text, add_special_tokens=False).ids)


def count(body):
    messages = body["messages"]
    check([m["role"] for m in messages] == ["system", "user"], "two-message request")
    return FRAMING + sum(size(m["content"]) for m in messages)
