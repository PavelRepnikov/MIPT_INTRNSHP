"""Show the first gain, regression and shared outcomes for each pickup branch."""

import argparse
import tempfile
from contextlib import closing
from pathlib import Path

from evaluator import simulator as sim
from search import logs
from search.resets import MatchedStarts

from .. import diagnose, movies
from ..policy import require
from . import carry, publish
from . import design as d

OUT = d.HERE / "videos"
KINDS = {
    (False, True): "Gain",
    (True, False): "Loss",
    (False, False): "Both miss",
    (True, True): "Both win",
}


def examples(selection, data):
    programs = data["policies"]
    preferred = data["preferred"]
    modes = ["double"]
    if preferred not in ("parent", "double"):
        modes.insert(0, preferred)
    cases = {}
    for mode in modes:
        for i, x in enumerate(data["features"]):
            a = programs["parent"]["outcomes"][i] == "W"
            b = programs[mode]["outcomes"][i] == "W"
            if mode == "double":
                group, slot = carry.route(selection["rules"][mode], x)
                if slot == 0:
                    continue
            else:
                if a == b:
                    continue
                group = mode
            cases.setdefault((mode, group, KINDS[a, b]), i)
    for name in KINDS.values():
        for (mode, group, kind), i in cases.items():
            if kind == name:
                yield i, mode, group, kind


def describe(root, folder, env=None):
    lock, selection, test = publish.content()
    data = test["data"]
    seeds = lock["plan"]["assessment"]
    clips, pairs = {}, []
    for i, mode, group, kind in examples(selection["data"], data):
        names = []
        for k in ("parent", mode):
            key = i, k
            if key not in clips:
                result = diagnose.trajectory(
                    root / "assessment", seeds[i], data["policies"][k]["policy"]
                )
                clips[key] = movies.clip(folder, env, i + 1, k, result, display=publish.LABELS[k])
                clips[key]["fps"] = result["simulator"]["control_hz"]
            names.append(clips[key]["file"])
        pairs.append(
            {
                "layout": i + 1,
                "program": mode,
                "branch": group,
                "kind": kind,
                "left": names[0],
                "right": names[1],
            }
        )
    return {
        "assessment": logs.digest(test),
        "pairs": pairs,
        "videos": {item["file"]: item for item in clips.values()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=d.ROOT)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        data = describe(args.root, args.out)
        require(data == logs.read(args.out / "index.json"), "same pickup videos")
    else:
        require(not args.out.exists(), "unused pickup video folder")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
            out = Path(tmp) / "videos"
            out.mkdir()
            with closing(sim.make_env(sim.PEG, False)) as raw:
                env = MatchedStarts(raw, args.root / "assessment", replay=True)
                data = describe(args.root, out, env)
            logs.write(out / "index.json", data)
            out.rename(args.out)
    print(f"{len(data['videos'])} clips in {len(data['pairs'])} pickup comparisons")


if __name__ == "__main__":
    main()
