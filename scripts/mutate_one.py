import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ermut import distortion, faults, model, mutators, validators


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("schema")
    ap.add_argument("--fault", default="F1_fk_flip", choices=list(faults.BY_NAME))
    ap.add_argument("--method", default="camo", choices=["naive", "camo"])
    ap.add_argument("--budget", type=int, default=20)
    ap.add_argument("--target", type=int, default=0, help="index into the fault's candidate list")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    seed = model.load(a.schema)
    print("seed findings:", {k: len(v) for k, v in validators.run_all(seed).items()})
    if a.list:
        for f in faults.ALL:
            print(f.name, f.candidates(seed))
        return
    f = faults.BY_NAME[a.fault]
    cands = f.candidates(seed)
    if not cands:
        sys.exit(f"{a.fault} has no applicable target in this schema")
    t = cands[a.target % len(cands)]
    mut, info, log = mutators.mutate(seed, f, t, random.Random(a.seed), a.method, a.budget)
    print("target:", t)
    for line in log:
        print("  ", line)
    print("fault still present (oracle):", f.holds(seed, mut, info))
    for v, fs in validators.run_all(mut).items():
        print(f"{v}: {'DETECTED' if fs else 'evaded'} ({len(fs)} findings)")
        for x in fs[:5]:
            print(f"     {x['rule']} {x['where']}: {x['msg']}")
    print("distortion:", {k: round(v, 3) for k, v in distortion.measure(seed, mut).items()})
    if a.out:
        model.save(mut, a.out)
        print("wrote", a.out)


if __name__ == "__main__":
    main()
