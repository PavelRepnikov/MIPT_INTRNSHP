"""Store the 2,048 matched reset frames and the four-program test journal."""

from .. import evidence, journals
from . import design as d

DIRECTORY = d.HERE / "evidence"


def allowed(stage, name):
    if stage != "test":
        return False
    if name == "manifest.json":
        return True
    roles = "|".join(d.ROLES)
    return journals.allowed(
        stage, name, rf"{d.SLOT:04d}/(?:{roles})", offset=r"(?:[0-9]{3}|1[0-9]{3}|20[0-4][0-9])"
    )


def binding(stage, receipts):
    return journals.binding(stage, receipts, d)


SCHEMA = evidence.ArchiveSchema(d.STAGES, allowed, binding)


def pack(stage="test"):
    return evidence.pack(stage, root=d.ROOT, directory=DIRECTORY, receipts=d.HERE, schema=SCHEMA)


def restore(destination=d.ROOT):
    return evidence.restore(destination, directory=DIRECTORY, receipts=d.HERE, schema=SCHEMA)


def verify(against=None, stage=None):
    return evidence.verify(
        directory=DIRECTORY,
        receipts=d.HERE,
        schema=SCHEMA,
        stages=(stage,) if stage else None,
        against=against,
    )


if __name__ == "__main__":
    journals.main(d, pack, verify, restore)
