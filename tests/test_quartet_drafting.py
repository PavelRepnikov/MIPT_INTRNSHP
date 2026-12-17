from itertools import product
from math import comb, prod

import pytest

from quartet import drafting
from search import population


@pytest.mark.parametrize("idea", population.PEG_IDEAS)
def test_one_unsent_message_and_original_hard_limit(idea):
    original = drafting.request(idea, compact=False)
    preview = drafting.request(idea, compact=True)
    assert preview["max_tokens"] == original["max_tokens"] == 4096
    end = "\n\n" + drafting.GUIDANCE
    assert preview["messages"][-1]["content"].endswith(end)
    preview["messages"][-1]["content"] = preview["messages"][-1]["content"].removesuffix(end)
    assert preview == original


def test_detection_matches_direct_enumeration():
    p0, p1, both = 0.3, 0.65, 0.25
    probabilities = (1 - p1 - p0 + 2 * both, p1 - both, p0 - both)
    overall = 0
    for sequence in product(range(3), repeat=9):
        positive = sequence.count(1)
        discordant = positive + sequence.count(2)
        extreme = sum(comb(discordant, k) for k in range(positive, discordant + 1))
        if 40 * extreme <= 2**discordant:
            overall += prod(probabilities[i] for i in sequence)
    assert drafting.detection(9, p0, p1, both) == pytest.approx(overall, abs=1e-13)


def test_all_changes_positive_and_no_discordance():
    p = 359 / 480
    assert drafting.detection(408, p, p, p) == 0
    assert drafting.detection(5, 0, 1, 0) == 0
    assert drafting.detection(6, 0, 1, 0) == 1
    assert drafting.detection(408, p, p + 0.08, p) > 0.999
    with pytest.raises(ValueError):
        drafting.detection(408, p, p + 0.08, 0)
