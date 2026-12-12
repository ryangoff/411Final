import argparse
import csv
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ermut import distortion, faults, model, mutators, validators

FIELDS = ["seed", "corpus", "fault", "target", "method", "budget", "fault_holds",
          "V1_caught", "V2_caught", "V3_caught", "n_V1", "n_V2", "n_V3", "evaded_inloop",
          "evaded_all", "V3_rules", "struct_edits", "struct_frac", "data_rows_changed",
          "data_frac", "steps", "mutant_file"]


def score(seed, mutant, info, fault, log):
    res = validators.run_all(mutant)
    row = {"fault_holds": int(fault.holds(seed, mutant, info))}
    for v in ("V1", "V2", "V3"):
        row[f"n_{v}"] = len(res[v])
        row[f"{v}_caught"] = int(bool(res[v]))
    row["evaded_inloop"] = int(not res["V1"] and not res["V2"])
    row["evaded_all"] = int(row["evaded_inloop"] and not res["V3"])
    row["V3_rules"] = "|".join(sorted({f["rule"] for f in res["V3"]}))
    row.update(distortion.measure(seed, mutant))
    row["steps"] = sum(1 for l in log if l.startswith(("repair", "disguise")))
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="data/seeds")
    ap.add_argument("--out", default="results/results.csv")
    ap.add_argument("--targets", type=int, default=3, help="max targets per seed x fault")
    ap.add_argument("--budgets", default="10", help="comma-separated M2 edit budgets")
    ap.add_argument("--faults", default="all", help="comma-separated fault names or 'all'")
    ap.add_argument("--seed", type=int, default=411)
    ap.add_argument("--save-mutants", default="", help="directory to write mutant JSON files")
    a = ap.parse_args()
    budgets = [int(b) for b in a.budgets.split(",")]
    flist = faults.ALL if a.faults == "all" else [faults.BY_NAME[f] for f in a.faults.split(",")]
    seeds = sorted(Path(a.seeds).glob("*.json"))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    t0, n = time.time(), 0
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, FIELDS)
        w.writeheader()
        for sp in seeds:
            seed = model.load(sp)
            if any(validators.run_all(seed).values()):
                print(f"skip {sp.name}: seed is not clean")
                continue
            corpus = seed["name"].split("_")[0] if seed["name"].startswith(("synthetic", "public")) else "hand"
            for fault in flist:
                rng = random.Random(f"{a.seed}-{seed['name']}-{fault.name}")
                cands = fault.candidates(seed)
                for ti, target in enumerate(rng.sample(cands, min(a.targets, len(cands)))):
                    configs = [("M1_naive", 0)] + [("M2_camouflage", b) for b in budgets]
                    for method, budget in configs:
                        r = random.Random(f"{a.seed}-{seed['name']}-{fault.name}-{ti}")
                        mut, info, log = mutators.mutate(seed, fault, target, r,
                                                         "naive" if method == "M1_naive" else "camo", budget)
                        row = {"seed": seed["name"], "corpus": corpus, "fault": fault.name,
                               "target": "|".join(f"{k}={v}" for k, v in target.items()),
                               "method": method, "budget": budget}
                        row.update(score(seed, mut, info, fault, log))
                        if a.save_mutants:
                            f = Path(a.save_mutants) / method / f"{seed['name']}__{fault.name}__{ti}_b{budget}.json"
                            mut["_meta"] = {"seed": seed["name"], "fault": fault.name, "target": target,
                                            "method": method, "budget": budget, "log": log}
                            model.save(mut, f)
                            row["mutant_file"] = str(f)
                        for k in ("struct_frac", "data_frac"):
                            row[k] = round(row[k], 4)
                        w.writerow(row)
                        n += 1
    print(f"wrote {n} rows to {a.out} in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
