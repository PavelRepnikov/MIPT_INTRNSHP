"""Run one candidate per fresh, fail-closed Linux worker."""

import hashlib
import os
import select
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

import numpy as np

from . import protocol
from ._isolation import ADDRESS_BYTES, CPU_SECONDS, MAX_FILES
from .rollout import Episode, run_episode, sensor_frame
from .simulator import OSC_TASKS

STARTUP_SECONDS = 10
POLICY_SECONDS = 30
LIMITS = {
    "cpu_seconds": CPU_SECONDS,
    "policy_seconds": POLICY_SECONDS,
    "address_bytes": ADDRESS_BYTES,
    "files": MAX_FILES,
}


class SandboxUnavailable(RuntimeError):
    """Setup failures must stop the run before any candidate code is sent."""


class CandidateSourceError(Exception):
    pass


class CandidateException(Exception):
    pass


class CandidateMemoryLimit(Exception):
    pass


class CandidateExited(Exception):
    pass


def load_source(path: Path) -> bytes:
    if path.suffix != ".py" or not path.is_file():
        raise ValueError("Choose a regular .py candidate file")
    with path.open("rb") as file:
        source = file.read(protocol.MAX_SOURCE + 1)
    if len(source) > protocol.MAX_SOURCE:
        raise ValueError("Candidates must fit in 64 KiB")
    return source


def identifier(source: bytes) -> str:
    return "candidate:" + hashlib.sha256(source).hexdigest()


def _mounts():
    # Mount only the trusted interpreter, NumPy, shared libraries and worker code.
    # The Python distribution and the project's virtual environment are separate.
    here = Path(__file__).resolve().parent
    numpy = Path(np.__file__).resolve().parent
    yield Path(sys.executable).resolve(), "/python/bin/python3.12"
    yield Path(sysconfig.get_path("stdlib")).resolve(), "/python/lib/python3.12"
    yield numpy, "/runtime/numpy"
    yield numpy.parent / "numpy.libs", "/runtime/numpy.libs"
    yield here / "_worker.py", "/runtime/worker.py"
    for module in ("__init__", "protocol", "policy", "_isolation", "robot"):
        yield here / f"{module}.py", f"/runtime/evaluator/{module}.py"
    for module in ("__init__", "geometry", "peg", "kits", "tools", "assembly"):
        yield here / "vision" / f"{module}.py", f"/runtime/evaluator/vision/{module}.py"
    # glibc's ELF loader and the shared objects needed by CPython and NumPy.
    dirs = [
        Path("/usr/lib/x86_64-linux-gnu"),
        Path("/usr/lib64"),
        Path("/usr/lib"),
        Path("/lib/x86_64-linux-gnu"),
        Path("/lib64"),
        Path(sys.base_prefix) / "lib",
    ]
    libraries = (
        "ld-linux-x86-64.so.2 libc.so.6 libm.so.6 libdl.so.2 libutil.so.1 librt.so.1 "
        "libpthread.so.0 libgcc_s.so.1 libz.so.1 libffi.so.8 libseccomp.so.2 "
        "libpython3.12.so.1.0 libstdc++.so.6"
    )
    for name in libraries.split():
        path = next((base / name for base in dirs if (base / name).is_file()), None)
        if path:
            yield path.resolve(), f"/lib64/{name}"


def _command(physics_only: bool, task: str) -> list[str]:
    bwrap = shutil.which("bwrap", path=os.defpath)
    if not bwrap:
        raise SandboxUnavailable("Bubblewrap is required for candidate evaluation")
    cmd = [
        bwrap,
        "--unshare-all",
        "--unshare-user",
        "--disable-userns",
        "--assert-userns-disabled",
        "--cap-drop",
        "ALL",
        "--new-session",
        "--die-with-parent",
        "--hostname",
        "worker",
        # Needed for Python hash initialization. All opens are denied after bootstrap.
        "--dev-bind",
        "/dev/urandom",
        "/dev/urandom",
        "--clearenv",
        "--setenv",
        "LD_LIBRARY_PATH",
        "/lib64",
        "--setenv",
        "OPENBLAS_NUM_THREADS",
        "1",
        "--setenv",
        "OMP_NUM_THREADS",
        "1",
    ]
    for src, dest in _mounts():
        if not src.exists():
            raise SandboxUnavailable(f"Missing worker runtime component {dest}")
        cmd.extend(["--ro-bind", str(src), dest])
    cmd.extend(
        [
            "--remount-ro",
            "/",
            "--chdir",
            "/",
            "--",
            "/python/bin/python3.12",
            "-I",
            "-B",
            "-S",
            "/runtime/worker.py",
            "joints" if physics_only else "rgbd",
            "osc" if task in OSC_TASKS else "panda",
        ]
    )
    return cmd


def run_candidate(
    env,
    source: bytes,
    *,
    seed: int,
    max_steps: int | None = None,
    physics_only: bool = False,
    policy_timeout_s: float = 5.0,
    on_frame=None,
    diagnostics: dict | None = None,
    phases: list[int] | None = None,
) -> Episode:
    """Start trusted runtime first. Candidate compilation is charged to its first action."""
    if not isinstance(source, bytes) or len(source) > protocol.MAX_SOURCE:
        raise ValueError("Expected at most 64 KiB of candidate bytes")
    command = _command(physics_only, env.spec.id)
    if phases is not None:
        if phases:
            raise ValueError("Phase trace must start empty")
        command.append("phases")
    with subprocess.Popen(
        command,
        cwd="/",
        env={},
        close_fds=True,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=0,
    ) as proc:
        try:
            reader, writer = proc.stdout.fileno(), proc.stdin.fileno()
            ready, _, _ = select.select([reader], [], [], STARTUP_SECONDS)
            if not ready or os.read(reader, 1) != protocol.READY:
                raise SandboxUnavailable(
                    "Worker startup failed. Check Bubblewrap, unprivileged user namespaces, "
                    "libseccomp.so.2 and the locked Python environment."
                )
            header = protocol.LENGTH.pack(len(source)) + source

            def policy(obs):
                nonlocal header
                # The evaluator's SIGALRM covers *both* pipes, including a candidate
                # that stops reading, writes too much data or stalls in native code.
                data = memoryview(header + sensor_frame(obs, physics_only))
                header = b""
                try:
                    while data:
                        data = data[os.write(writer, data) :]
                except BrokenPipeError:
                    pass  # a load error may already be waiting on the other pipe
                reply = os.read(reader, protocol.RESPONSE.size + 1)
                if len(reply) != protocol.RESPONSE.size:
                    raise CandidateExited
                status, *values = protocol.RESPONSE.unpack(reply)
                if phases is not None and status in protocol.PHASE_OK:
                    current = protocol.PHASE_OK.index(status)
                    # The tag is untrusted. Only the fixed driver order may
                    # be reported. It cannot change reward or termination.
                    previous = phases[-1] if phases else 0
                    if current != previous and (not phases or current != (previous + 1) % 4):
                        raise CandidateException
                    phases.append(current)
                    return values
                if status == protocol.OK and phases is None:
                    return values  # validate again in the evaluator
                if status == protocol.INVALID:
                    return None
                if status == protocol.BAD_SOURCE:
                    raise CandidateSourceError
                if status == protocol.MEMORY:
                    raise CandidateMemoryLimit
                if status == protocol.EXCEPTION and diagnostics is not None:
                    code, line = values[:2]
                    if code.is_integer() and 0 <= code < len(protocol.EXCEPTIONS):
                        diagnostics["exception"] = protocol.EXCEPTIONS[int(code)]
                    if line.is_integer() and 1 <= line <= source.count(b"\n") + 1:
                        diagnostics["line"] = int(line)
                raise CandidateException

            return run_episode(
                env,
                policy,
                seed=seed,
                max_steps=max_steps,
                physics_only=physics_only,
                policy_timeout_s=policy_timeout_s,
                policy_budget_s=POLICY_SECONDS,
                on_frame=on_frame,
            )
        finally:
            # Do not let a timed-out child keep pipes open during Popen cleanup.
            proc.kill()
            proc.wait(timeout=2)
