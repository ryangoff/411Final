import argparse
import csv
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ermut import faults, model, mutators, render, validators


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="data/seeds")
    ap.add_argument("--n", type=int, default=10, help="items per class (clean, M1, M2)")
    ap.add_argument("--budget", type=int, default=20)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="review")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    seeds = [model.load(p) for p in sorted(Path(a.seeds).glob("*.json")) if not p.name.startswith("synthetic")]
    items = []
    for s in rng.sample(seeds, min(a.n, len(seeds))):
        items.append(("clean", "-", s["name"], s))
    pool = []
    for s in seeds:
        for f in faults.ALL:
            for t in f.candidates(s):
                pool.append((s, f, t))
    rng.shuffle(pool)
    m1 = m2 = 0
    for s, f, t in pool:
        if m1 >= a.n and m2 >= a.n:
            break
        r = random.Random(rng.random())
        if m2 < a.n:
            mut, info, _ = mutators.mutate(s, f, t, random.Random(r.random()), "camo", a.budget)
            if f.holds(s, mut, info) and not any(validators.run_all(mut).values()):
                items.append(("M2", f.name, s["name"], mut))
                m2 += 1
                continue
        if m1 < a.n:
            mut, info, _ = mutators.mutate(s, f, t, random.Random(r.random()), "naive")
            items.append(("M1", f.name, s["name"], mut))
            m1 += 1
    rng.shuffle(items)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cards = [render.card(m, f"Diagram {i + 1:02d}") for i, (_, _, _, m) in enumerate(items)]
    (out / "packet.html").write_text(render.PAGE.format(cards="\n".join(cards)), encoding="utf-8")
    with open(out / "answer_key.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["item", "class", "fault", "seed"])
        for i, (cls, f, sn, _) in enumerate(items):
            w.writerow([i + 1, cls, f, sn])
    with open(out / "response_template.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["item", "verdict", "note"])
        for i in range(len(items)):
            w.writerow([i + 1, "", ""])
    print(f"{len(items)} items ({sum(c == 'clean' for c, *_ in items)} clean, {m1} M1, {m2} M2) -> {out}")


if __name__ == "__main__":
    main()
