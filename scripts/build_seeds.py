import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ermut import builder, model, validators


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--domains", default="data/domains.json,data/domains_public.json",
                    help="comma-separated spec files")
    ap.add_argument("--synthetic", type=int, default=60)
    ap.add_argument("--seed", type=int, default=411)
    ap.add_argument("--out", default="data/seeds")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    specs = [sp for f in a.domains.split(",") for sp in json.load(open(f, encoding="utf-8"))]
    rng = random.Random(a.seed)
    specs += [builder.random_spec(i, rng) for i in range(a.synthetic)]
    bad = 0
    for i, spec in enumerate(specs):
        sch = builder.build(spec, seed=a.seed + i)
        findings = [f for fs in validators.run_all(sch).values() for f in fs]
        if findings:
            bad += 1
            print(f"[seed invalid] {spec['name']}: {findings[:3]}")
            continue
        model.save(sch, out / f"{sch['name']}.json")
    print(f"wrote {len(specs) - bad} seeds to {out} ({bad} rejected)")


if __name__ == "__main__":
    main()
