import argparse
import csv
import itertools
from pathlib import Path


def kappa(a, b):
    items = [i for i in a if i in b]
    if not items:
        return float("nan")
    po = sum(a[i] == b[i] for i in items) / len(items)
    labels = {"ok", "error"}
    pe = sum((sum(a[i] == l for i in items) / len(items)) * (sum(b[i] == l for i in items) / len(items)) for l in labels)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("responses", nargs="+")
    ap.add_argument("--key", default="review/answer_key.csv")
    ap.add_argument("--out", default="results/tables/table5_human.csv")
    a = ap.parse_args()
    key = {int(r["item"]): r for r in csv.DictReader(open(a.key, encoding="utf-8"))}
    verdicts = {}
    for p in a.responses:
        v = {}
        for r in csv.DictReader(open(p, encoding="utf-8")):
            x = r["verdict"].strip().lower()
            if x in ("ok", "error"):
                v[int(r["item"])] = x
        verdicts[Path(p).stem.replace("responses_", "")] = v
    rows = []
    for name, v in list(verdicts.items()) + [("pooled", None)]:
        pairs = [(i, x) for vv in (verdicts.values() if v is None else [v]) for i, x in vv.items()]

        def rate(cls, want):
            sel = [x for i, x in pairs if key[i]["class"] == cls]
            return (sum(x == want for x in sel) / len(sel), len(sel)) if sel else (float("nan"), 0)
        d1, n1 = rate("M1", "error")
        d2, n2 = rate("M2", "error")
        fa, n0 = rate("clean", "error")
        rows.append([name, n0, n1, n2, f"{d1:.2f}", f"{d2:.2f}", f"{1 - d2:.2f}", f"{fa:.2f}"])
    header = ["reviewer", "clean judged", "M1 judged", "M2 judged", "M1 detected", "M2 detected",
              "M2 human escape", "false alarm on clean"]
    for r in [header] + rows:
        print(" | ".join(str(x) for x in r))
    for (na, va), (nb, vb) in itertools.combinations(verdicts.items(), 2):
        print(f"Cohen's kappa {na} vs {nb}: {kappa(va, vb):.2f}")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows([header] + rows)


if __name__ == "__main__":
    main()
