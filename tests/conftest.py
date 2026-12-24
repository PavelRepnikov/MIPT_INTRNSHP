"""Run the original test suite with its registered imports and relative paths."""

import importlib
import os
import sys
from contextlib import chdir

import pytest

from lab import prepare

WORKSPACE = prepare()
sys.path.insert(0, os.fspath(WORKSPACE))
# Pytest later prepends the repository when importing tests.*. Bind this one
# shared package first so its own relative data paths use the experiment tree.
importlib.import_module("benchmarks")


@pytest.fixture(scope="session", autouse=True)
def experiment_paths():
    # Keep pytest discovery and node IDs relative to the public source tree.
    with chdir(WORKSPACE):
        yield
