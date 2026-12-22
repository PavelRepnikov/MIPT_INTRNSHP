"""Run the frozen training CPU probe twice per logical CPU, reversing order in pair two."""

import argparse
import os
import subprocess
import sys
from pathlib import Path

from discovery.design import check
from experiments import records
from search import logs
from study import register

from . import plan

ORDER = (("a1", 14), ("b1", 16), ("b2", 16), ("a2", 14))
OUT = plan.HERE / "affinity"
SCOPE = plan.HERE / "AFFINITY_RU.md"


def topology(cpu):
    base = Path(f"/sys/devices/system/cpu/cpu{cpu}")
    return {
        "logical_cpu": cpu,
        "core_id": int((base / "topology/core_id").read_text()),
        "siblings": (base / "topology/thread_siblings_list").read_text().strip(),
        "max_khz": int((base / "cpufreq/cpuinfo_max_freq").read_text()),
        "governor": (base / "cpufreq/scaling_governor").read_text().strip(),
    }


def run(root, work, out):
    code = Path(__file__).resolve()
    check(register.publication(SCOPE) == register.publication(code), "paired CPU check published")
    allowed = os.sched_getaffinity(0)
    check({cpu for _, cpu in ORDER} <= allowed, "both logical CPUs available")
    context = {
        "code": records.file_hash(code),
        "plan": records.file_hash(SCOPE),
        "sample": logs.digest(logs.read(plan.RECEIPTS / "runtime.json")),
        "policy": logs.digest(logs.read(plan.HERE / "replay/policy.json")),
        "order": [{"pass": name, **topology(cpu)} for name, cpu in ORDER],
    }
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    with logs.locked(work):
        binding = work / "allocation.json"
        if not binding.exists():
            check({p.name for p in work.iterdir()} == {".lock"}, "new CPU work directory")
            check(not any(out.iterdir()), "new CPU output directory")
            logs.write(binding, context)
        check(logs.read(binding) == context, "same CPU allocation")
        command = [sys.executable, "-u", "-m", "intent.runtime", "--root", root]
        hashes = {}
        for name, cpu in ORDER:
            target = out / (name + ".json")
            args = ["--verify"] if target.exists() else ["--work", work / name]
            print(name, "CPU", cpu, *args, flush=True)
            try:
                os.sched_setaffinity(0, {cpu})
                check(os.sched_getaffinity(0) == {cpu}, "one logical CPU")
                subprocess.run([*command, "--output", target, *args], check=True)
            finally:
                os.sched_setaffinity(0, allowed)
            hashes[name] = logs.digest(logs.read(target))
        manifest = out / "allocation.json"
        result = {**context, "passes": hashes}
        if not manifest.exists():
            logs.write(manifest, result)
        check(logs.read(manifest) == result, "same four CPU passes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=plan.ROOT)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    run(args.root, args.work, args.out)


if __name__ == "__main__":
    main()
