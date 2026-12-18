"""Pack or restore complete preservation journals with their own receipts."""

from .. import evidence, journals
from . import design as d

DIRECTORY = d.HERE / "evidence"


def allowed(stage, name):
    role = r"policy(?:[0-6][0-9]{2}|7[0-5][0-9]|76[0-8])" if stage == "screen" else r"policy0[0-4]"
    return journals.allowed(stage, name, rf"000[12]/{role}")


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
