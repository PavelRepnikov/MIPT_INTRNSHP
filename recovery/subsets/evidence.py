"""Pack or restore complete phase experiment journals in the common archive format."""

from .. import evidence, journals
from . import design as d

DIRECTORY = d.HERE / "evidence"


def allowed(stage, name):
    role = (
        r"(?:masked|usual|context)(?:0[1-9]|1[0-4])"
        if stage == "screen"
        else r"policy(?:0[0-9]|1[0-2])"
    )
    return journals.allowed(stage, name, rf"[0-9]{{4}}/{role}")


def binding(stage, receipts):
    return journals.binding(stage, receipts, d)


SCHEMA = evidence.ArchiveSchema(d.STAGES, allowed, binding)


def pack(stage):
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


def main():
    journals.main(d, pack, verify, restore)


if __name__ == "__main__":
    main()
