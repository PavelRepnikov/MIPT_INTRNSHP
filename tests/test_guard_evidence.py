"""Check the possible archive paths independently from the generated data."""

import pytest

from evaluator.simulator import PEG
from guard.evidence import allowed, case, protocol


@pytest.mark.parametrize(
    ("stage", "path", "fixed", "live"),
    [
        ("test", "manifest.json", True, False),
        ("survey", "manifest.json", False, True),
        ("test", "test/seal.json", True, True),
        ("test", f"test/{PEG}/0170/guard/panel.json", True, False),
        ("test", f"dispatch/test/{PEG}/0170/parent/batch-8184/intent.json", True, False),
        ("test", f"dispatch/test/{PEG}/0001/policy0/batch-1528/complete.json", False, True),
        ("test", f"test/{PEG}/0012/policy4/program.py", False, True),
        ("test", f"test/{PEG}/0012/policy5/program.py", False, False),
        ("test", f"test/{PEG}/0171/open/21453.json", False, False),
        ("test", f"test/{PEG}/0170/guard/request.json", False, False),
        ("test", f"test/{PEG}/starts/456.bin", True, True),
        ("survey", "survey/resets/456.json", False, True),
        ("parents", f"parents/{PEG}/0001/parent/program.py", False, True),
        ("parents", f"parents/{PEG}/0001/parent/response.json", False, False),
        ("repairs", f"repairs/{PEG}/0002/open1/request.json", False, True),
        ("repairs", f"repairs/{PEG}/0002/focused4/response.json", False, True),
        ("repairs", f"repairs/{PEG}/0002/wrapped2/decision.json", False, True),
        ("repairs", f"dispatch/repairs/{PEG}/0002/wrapped2/batch-000/73.json", False, True),
        ("repairs", f"repairs/{PEG}/0002/wrapped2/response.json", False, False),
        ("repairs", f"repairs/{PEG}/0002/open0/decision.json", False, False),
        ("test", f"test/{PEG}/0170/open/../../.env", False, False),
        ("test", f"test/{PEG}/0012/policy0/../../.env", False, False),
        ("test", f"/test/{PEG}/0012/policy0/789.json", False, False),
        ("test", ".env", False, False),
        ("anything", "manifest.json", False, False),
    ],
)
def test_separate_journal_grammars(stage, path, fixed, live):
    assert allowed(case, stage, path) is fixed
    assert allowed(protocol, stage, path) is live
