"""One trusted callback, one independently seeded environment, one scored attempt."""

import hashlib
import math
import signal
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field

import numpy as np

from . import protocol
from . import simulator as sim
from .policy import Observation, Policy, validate_action


@dataclass
class Episode:
    task: str
    seed: int
    limit: int
    outcome: str
    terminated: bool
    truncated: bool
    actions: list[list[float]]
    layout_hash: str
    state_hashes: list[str]  # reset first, then one per accepted action
    elapsed_s: float
    policy_s: float
    error_type: str | None = None
    milestones: dict[str, int] = field(default_factory=dict)
    reset_sensor_hash: str | None = None

    @property
    def success(self) -> bool:
        return self.outcome == "success"


class _Deadline(BaseException):
    """Interrupt a stalled trusted Python callback on the Linux main thread."""


class EvaluationError(RuntimeError):
    """Evaluator-side faults must not be attributed to an untrusted program."""


def sensor_frame(obs: Observation, physics_only: bool) -> bytes:
    try:
        return protocol.encode(obs, physics_only)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise EvaluationError("Cannot encode the public sensor frame") from exc


def _expired(*_):
    raise _Deadline


@contextmanager
def _deadline(timeout: float):
    if signal.getitimer(signal.ITIMER_REAL)[0]:
        raise RuntimeError("The evaluator needs an unused real-time interval timer")
    previous = signal.signal(signal.SIGALRM, _expired)
    try:
        signal.setitimer(signal.ITIMER_REAL, timeout)
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def _flag(value) -> bool:
    data = sim.array(value)
    if data.size != 1 or data.dtype != np.bool_:
        raise ValueError("Expected one boolean for a single environment")
    return bool(data.item())


def run_episode(
    env,
    policy: Policy,
    *,
    seed: int,
    max_steps: int | None = None,
    physics_only: bool = False,
    policy_timeout_s: float = 5.0,
    policy_budget_s: float | None = None,
    on_frame: Callable[[Observation], None] | None = None,
) -> Episode:
    """Score native success once. Infrastructure failures propagate to the caller."""
    task = env.spec.id
    horizon = sim.HORIZONS[task]
    limit = horizon if max_steps is None else max_steps
    if not 1 <= limit <= horizon:
        raise ValueError(f"{task} expects 1 to {horizon} steps")
    if not 0 <= seed < 2**32:
        raise ValueError("Seed must be an unsigned 32-bit integer")
    if not math.isfinite(policy_timeout_s) or policy_timeout_s <= 0:
        raise ValueError("The policy timeout must be finite and positive")
    if policy_budget_s is not None and (not math.isfinite(policy_budget_s) or policy_budget_s <= 0):
        raise ValueError("The policy budget must be finite and positive")

    started = time.perf_counter()
    raw, reset_info = env.reset(seed=seed, options={"reconfigure": True})
    if not reset_info["reconfigure"]:
        raise RuntimeError("Simulator skipped the requested scene reconfiguration")
    observation = sim.observe(raw, physics_only)
    reset_sensor_hash = hashlib.sha256(sensor_frame(observation, physics_only)).hexdigest()
    hashes = [sim.state_hash(env)]
    layout = sim.layout_hash(env)
    actions = []
    milestones = {}
    policy_time = 0.0
    terminated = truncated = False
    error = None
    outcome = "step_limit"
    if on_frame:
        on_frame(observation)

    for _ in range(limit):
        timeout = policy_timeout_s
        if policy_budget_s is not None:
            timeout = min(timeout, policy_budget_s - policy_time)
            if timeout <= 0:
                outcome = "policy_timeout"
                break
        before = time.perf_counter()
        try:
            with _deadline(timeout):
                try:
                    proposed = policy(observation)
                except EvaluationError:
                    raise
                except Exception as exc:  # noqa: BLE001 - any callback failure costs this attempt
                    # Exception messages may contain sensitive data. Log only the class.
                    outcome, error = "policy_error", type(exc).__name__
                    break
        except _Deadline:
            outcome = "policy_timeout"
            break
        finally:
            duration = time.perf_counter() - before
            policy_time += duration
        if duration > timeout:
            outcome = "policy_timeout"
            break
        try:
            action = validate_action(proposed)
        except (ValueError, TypeError, OverflowError):
            outcome = "invalid_action"
            break

        raw, _, term, trunc, info = env.step(action)
        actions.append(action.tolist())
        hashes.append(sim.state_hash(env))
        flags = sim.milestones(env, info)
        if "assembled" in milestones and not flags["assembled"]:
            milestones.setdefault("lost_assembly", len(actions))
        if "first_piece_assembled" in milestones and not flags["first_piece_assembled"]:
            milestones.setdefault("lost_insert", len(actions))
        for name, reached in flags.items():
            if reached:
                milestones.setdefault(name, len(actions))
        observation = sim.observe(raw, physics_only)
        if on_frame:
            on_frame(observation)
        terminated, truncated = _flag(term), _flag(trunc)
        # Native success on the very last allowed step still counts.
        if _flag(info["success"]):
            outcome = "success"
            break
        if terminated:
            outcome = "terminated"
            break
        if truncated:
            outcome = "truncated"
            break

    return Episode(
        task=task,
        seed=seed,
        limit=limit,
        outcome=outcome,
        terminated=terminated,
        truncated=truncated,
        actions=actions,
        layout_hash=layout,
        state_hashes=hashes,
        elapsed_s=time.perf_counter() - started,
        policy_s=policy_time,
        error_type=error,
        milestones=milestones,
        reset_sensor_hash=reset_sensor_hash,
    )
