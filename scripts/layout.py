"""Public paths for the experiment files frozen at the end of pilot five."""

from pathlib import Path

SNAPSHOT = "35ce67e63548cf7781c0f32247daddaab134eb08"

GROUPS = {
    "src": ("evaluator", "search", "collection"),
    "studies": ("experiments", "study", "report"),
    "engineering": ("cross", "wrist", "quartet", "recovery", "guard", "rewind", "joint"),
    "pilots": ("discovery", "lessons", "intent", "retention", "contrast"),
}
PARENT = {name: group for group, names in GROUPS.items() for name in names}
ASSIGNMENT = Path("references/assignment.pdf")


def public(path):
    """Map original paths, including the mirrored copy of a document, to the new tree."""
    if path == Path("test_task_evolve (3).pdf"):
        return ASSIGNMENT
    if not path.parts:
        return path
    if path.parts[0] == "docs":
        return Path("docs") / public(path.relative_to("docs"))
    return Path(PARENT.get(path.parts[0], "")) / path
