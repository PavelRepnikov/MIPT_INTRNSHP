"""Independent window logic and controller hashes are tested on synthetic inputs."""

import random

import pytest

from discovery import program
from evaluator import sandbox
from intent import markers
from retention import check


def test_independent_gap_window():
    rng = random.Random(13751)
    for i in range(600):
        n = rng.randrange(100)
        sign = [rng.choice([-1, -1, 0, 0, 0, 0, 0, 1]) for _ in range(n)]
        gap = (
            [rng.choice([0, 5, 6, 6, 6, 7, 9, 10, 75, 80]) for _ in sign]
            if i % 2
            else [min(82, max(1, 37 + int(rng.gauss(0, 1.3)))) for _ in sign]
        )
        z = [rng.randrange(150) for _ in sign]
        actual = check.observe(
            [[0] * 6 + [v] for v in sign],
            [[0] * 4] + [[0, 0, h, g] for h, g in zip(z, gap, strict=True)],
        )
        trusted = markers.detect(sign, z, gap)
        assert actual == tuple(trusted[k] for k in ("close", "rise", "hold"))


def test_binding_and_tamper_resistance():
    text = "```python\ndef act(obs):return [V/10]*7\n```"
    for v in range(3):
        assert check.controller(text, v) == sandbox.identifier(program.bind(text, v))
    with pytest.raises(ValueError, match="checksum"):
        check.signed(b'{"checksum":"wrong","slots":60}')


def test_published_results_if_available():
    if (check.HERE / "results/journal.json").exists():
        data = check.verify()
        assert data["usage"]["reservations"] == 60
        assert data["primary"]["n"] == 1280
        assert 10 <= data["different_pairs"] <= 30
