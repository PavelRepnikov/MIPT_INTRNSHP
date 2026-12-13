"""One trusted policy, one independently seeded environment, one scored attempt."""

import math
import signal
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass

import numpy as np

from . import simulator as sim
from .policy import Observation, Policy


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

    @property
    def success(self) -> bool:
        return self.outcome == "success"


class _Deadline(BaseException):
    """Interrupt a stalled trusted Python callback on the Linux main thread."""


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


def validate_action(action) -> np.ndarray:
    values = np.asarray(action)
    if values.shape != (7,) or values.dtype.kind not in "iuf":
        raise ValueError("Expected seven numeric controller values")
    if not np.isfinite(values).all() or (values < -1).any() or (values > 1).any():
        raise ValueError("Controller values must be finite and in [-1, 1]")
    return values.astype(np.float32, copy=True)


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

    started = time.perf_counter()
    raw, reset_info = env.reset(seed=seed, options={"reconfigure": True})
    if not reset_info["reconfigure"]:
        raise RuntimeError("ManiSkill skipped the requested scene reconfiguration")
    observation = sim.observe(raw, physics_only)
    hashes = [sim.state_hash(env)]
    layout = sim.layout_hash(env)
    actions = []
    policy_time = 0.0
    terminated = truncated = False
    error = None
    outcome = "step_limit"
    if on_frame:
        on_frame(observation)

    for _ in range(limit):
        before = time.perf_counter()
        try:
            with _deadline(policy_timeout_s):
                try:
                    proposed = policy(observation)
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
        if duration > policy_timeout_s:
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
    )
