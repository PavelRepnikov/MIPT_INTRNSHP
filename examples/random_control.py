"""Repeat the same open-loop action stream for every initial layout."""

rng = np.random.default_rng(20261213)  # noqa: F821


def act(obs):
    return rng.uniform(-1, 1, size=7)
