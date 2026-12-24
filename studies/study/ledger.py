"""An ordered, resumable journal for one stage. Only its last intent can be outstanding."""

import hashlib

from search import logs


class Journal:
    """Bind each paid attempt to its input and verify the whole prefix before extending it."""

    def __init__(self, path, previous, *, readonly=False):
        self.path = path
        self.cursor = path / "cursor.json"
        self.seal = path / "seal.json"
        self.readonly = readonly or self.seal.exists()
        self.head = logs.digest(previous)
        self.count = 0
        if not self.cursor.exists():
            if self.readonly or path.exists():
                raise ValueError(f"Missing stage cursor for {path.name}")
            path.mkdir()
            logs.write(self.cursor, self._state())
        self.saved = logs.read(self.cursor)

    def _state(self, pending=None):
        return {"head": self.head, "count": self.count, "pending": pending}

    def _intent(self, file, binding):
        """Return False for completed work, True for a new intent and None on recovery."""
        if self.count < self.saved["count"]:
            if not file.is_file():
                raise ValueError(f"Missing completed record {file.name}")
            return False
        key = {"file": file.relative_to(self.path).as_posix(), "input": binding}
        if self.readonly or self.saved != self._state(self.saved["pending"]):
            raise ValueError("Stage is sealed or its input history has changed")
        if self.saved["pending"]:
            if self.saved["pending"] != key:
                raise ValueError("Outstanding attempt belongs to different inputs")
            return None
        if file.exists():
            raise ValueError(f"Preexisting data outside the journal at {key['file']}")
        file.parent.mkdir(parents=True, exist_ok=True)
        self.saved = self._state(key)
        logs.write(self.cursor, self.saved)
        return True

    def _commit(self, file, binding, digest):
        key = file.relative_to(self.path).as_posix()
        self.head = logs.digest([self.head, key, binding, digest])
        self.count += 1
        if self.count > self.saved["count"]:
            self.saved = self._state()
            logs.write(self.cursor, self.saved)

    def attempt(self, file, binding, produce, *, lost):
        """Never reissue a reserved request or episode, even after an uncertain failure."""
        fresh = self._intent(file, binding)
        if file.exists():
            data = logs.read(file)
        else:
            data = produce() if fresh else lost
            logs.write(file, data)
        self._commit(file, binding, logs.digest(data))
        return data

    def fixed(self, file, data):
        """A deterministic artifact, safe to reconstruct only at an unfinished cursor."""
        digest = logs.digest(data)
        self._intent(file, digest)
        if file.exists():
            if logs.read(file) != data:
                raise ValueError(f"Different reconstructed data for {file.name}")
        else:
            logs.write(file, data)
        self._commit(file, digest, digest)

    def program(self, file, source):
        digest = hashlib.sha256(source).hexdigest()
        self._intent(file, digest)
        if file.exists():
            if file.read_bytes() != source:
                raise ValueError("Saved program differs from the accepted model reply")
        else:
            tmp = file.with_suffix(".tmp")
            tmp.write_bytes(source)
            tmp.replace(file)
        self._commit(file, digest, digest)

    def finish(self, summary):
        if self.saved != self._state():
            raise ValueError("Incomplete or changed stage journal")
        result = {**self.saved, "summary": logs.digest(summary)}
        if self.readonly:
            if logs.read(self.seal) != result:
                raise ValueError("Stage audit disagrees with the seal")
        else:
            logs.write(self.seal, result)
        return result
