"""Entrypoint mounted inside Bubblewrap. Never run this script on the host."""

import os
import sys

if __name__ != "__main__" or sys.argv[0] != "/runtime/worker.py":
    raise SystemExit("Launch candidates through the evaluator")

sys.path.insert(0, "/runtime")

import numpy as np

from evaluator import protocol, robot
from evaluator._isolation import restrict
from evaluator.policy import validate_action


def fail(status, code=0, line=0):
    os.write(1, protocol.RESPONSE.pack(status, code, line, 0, 0, 0, 0, 0))
    os._exit(1)


def serve():
    physics_only = sys.argv[1] == "joints"
    report_phase = sys.argv[3:] == ["phases"]
    size = protocol.frame_size(physics_only)
    stream = sys.stdin.buffer
    # Drop prints, tracebacks and user-controlled text. Only fixed-size messages
    # on fd 1 are interpreted by the evaluator, and every response is untrusted.
    sys.stdout = sys.stderr
    restrict()
    os.write(1, protocol.READY)
    length = protocol.LENGTH.unpack(stream.read(protocol.LENGTH.size))[0]
    if length > protocol.MAX_SOURCE:
        fail(protocol.BAD_SOURCE)
    source = stream.read(length)
    calibration = {"panda": robot.MANISKILL, "osc": robot.TOOLHANG}[sys.argv[2]]
    namespace = {"np": np, "robot": calibration, "__name__": "candidate"}
    try:
        code = compile(source.decode("utf-8"), "<candidate>", "exec")
        exec(code, namespace)  # noqa: S102 - only after the Linux restrictions and probes pass
        act = namespace.get("act")
        if not callable(act):
            fail(protocol.BAD_SOURCE)
    except (SyntaxError, UnicodeError, ValueError):
        fail(protocol.BAD_SOURCE)
    while True:
        frame = stream.read(size)
        if not frame:
            os._exit(0)
        status = protocol.OK
        if report_phase:
            phase = namespace.get("_phase")
            if type(phase) is not int or not 0 <= phase < 4:
                fail(protocol.BAD_SOURCE)
            status = protocol.PHASE_OK[phase]  # phase before act advances the driver
        proposed = act(protocol.decode(frame, physics_only))
        try:
            action = validate_action(proposed)
        except (ValueError, TypeError, OverflowError):
            fail(protocol.INVALID)
        os.write(1, protocol.RESPONSE.pack(status, *action))


try:
    serve()
except MemoryError:
    fail(protocol.MEMORY)
except BaseException as exc:  # noqa: BLE001 - handle even an untrusted SystemExit
    # Only send an enum and the innermost source line. The parent validates
    # both, even if a candidate has forged the entire reply.
    name = type(exc).__name__
    code = protocol.EXCEPTIONS.index(name) if name in protocol.EXCEPTIONS else 0
    line = 0
    tb = exc.__traceback__
    while tb is not None:
        if tb.tb_frame.f_code.co_filename == "<candidate>":
            line = tb.tb_lineno
        tb = tb.tb_next
    fail(protocol.EXCEPTION, code, line)
