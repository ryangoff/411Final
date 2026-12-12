import argparse
import csv
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ermut import model

C = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]
SEQ = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#ffffff"
plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "DejaVu Serif"],
                     "font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.dpi": 200})


def short(f):
    return f.split("_", 1)[0] + " " + f.split("_", 1)[1].replace("_", " ")


def pct(x):
    return f"{100 * x:.1f}%"


def write_table(rows, header, path_base, title):
    with open(f"{path_base}.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    with open(f"{path_base}.md", "w", encoding="utf-8") as fh:
        fh.write(f"**{title}**\n\n| " + " | ".join(header) + " |\n|" + "---|" * len(header) + "\n")
        for r in rows:
            fh.write("| " + " | ".join(str(x) for x in r) + " |\n")


def mean(rows, k):
    return st.mean(float(r[k]) for r in rows) if rows else 0.0


def rate(rows, k):
    return sum(int(r[k]) for r in rows) / len(rows) if rows else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default="results/results.csv")
    ap.add_argument("--seeds", default="data/seeds")
    ap.add_argument("--main-budget", type=int, default=20)
    ap.add_argument("--out", default="results")
    a = ap.parse_args()
    out = Path(a.out)
    (out / "figures").mkdir(parents=True, exist_ok=True)
    (out / "tables").mkdir(parents=True, exist_ok=True)
    R = list(csv.DictReader(open(a.results, encoding="utf-8")))
    faults = sorted({r["fault"] for r in R})
    budgets = sorted({int(r["budget"]) for r in R if r["method"] == "M2_camouflage"})
    mb = a.main_budget if a.main_budget in budgets else budgets[-1]
    g = defaultdict(list)
    for r in R:
        key = "M1" if r["method"] == "M1_naive" else f"M2@{r['budget']}"
        g[(r["fault"], key)].append(r)
        g[("ALL", key)].append(r)
    M2 = f"M2@{mb}"

    corp = defaultdict(lambda: [0, 0, 0, 0, 0, 0])
    for p in sorted(Path(a.seeds).glob("*.json")):
        s = model.load(p)
        c = corp["synthetic" if s["name"].startswith("synthetic") else "public (adapted)" if s["name"].startswith("public") else "hand-written"]
        c[0] += 1
        c[1] += len(s["entities"])
        c[2] += len(s["relationships"])
        c[3] += sum(e["weak"] for e in s["entities"].values())
        c[4] += sum(e["associative"] for e in s["entities"].values())
        c[5] += sum(len(v) for v in s["data"].values())
    rows = [[k, v[0], v[1], v[2], v[3], v[4], v[5]] for k, v in corp.items()]
    rows.append(["total"] + [sum(r[i] for r in rows) for i in range(1, 7)])
    write_table(rows, ["corpus", "schemas", "entities", "relationships", "weak entities",
                       "associative entities", "sample rows"], out / "tables" / "table1_corpus",
                "Table 1. Seed corpus")

    rows = []
    for f in faults + ["ALL"]:
        for key, label in (("M1", "M1 naive"), (M2, f"M2 camouflage (budget {mb})")):
            rs = g[(f, key)]
            rows.append([f if f == "ALL" else short(f), label, len(rs), pct(rate(rs, "fault_holds")),
                         pct(rate(rs, "V1_caught")), pct(rate(rs, "V2_caught")), pct(rate(rs, "V3_caught")),
                         pct(rate(rs, "evaded_inloop")), pct(rate(rs, "evaded_all")),
                         f"{mean(rs, 'struct_edits'):.1f}", pct(mean(rs, "data_frac"))])
    write_table(rows, ["fault", "method", "mutants", "fault holds", "V1 detects", "V2 detects",
                       "V3 detects", "evades V1+V2", "evades V1+V2+V3", "struct. edits",
                       "data rows changed"], out / "tables" / "table2_main", "Table 2. Detection and evasion by fault and method")

    cnt, tot = defaultdict(int), defaultdict(int)
    for f in faults:
        for r in g[(f, M2)]:
            if r["evaded_inloop"] == "1":
                tot[f] += 1
                for rule in filter(None, r["V3_rules"].split("|")):
                    cnt[(f, rule)] += 1
    rules = sorted({k[1] for k in cnt})
    rows = [[short(f), tot[f]] + [cnt[(f, ru)] for ru in rules] for f in faults]
    write_table(rows, ["fault", "M2 mutants evading V1+V2"] + [f"V3 {ru}" for ru in rules],
                out / "tables" / "table3_v3_rules", "Table 3. Held-out validator V3: rules that fire on M2 mutants that evaded V1+V2")

    rows = []
    for b in [0] + budgets:
        key = "M1" if b == 0 else f"M2@{b}"
        rs = g[("ALL", key)]
        rows.append([("M1 (0)" if b == 0 else b), len(rs), pct(rate(rs, "evaded_inloop")), pct(rate(rs, "evaded_all")),
                     f"{mean(rs, 'struct_edits'):.2f}", pct(mean(rs, "data_frac")), f"{mean(rs, 'steps'):.2f}"])
    write_table(rows, ["budget", "mutants", "evades V1+V2", "evades V1+V2+V3", "struct. edits",
                       "data rows changed", "edits used"], out / "tables" / "table4_budget", "Table 4. Effect of the M2 edit budget (all faults)")

    rows = []
    for corpus in sorted({r["corpus"] for r in R}):
        for key, label in (("M1", "M1 naive"), (M2, f"M2 (budget {mb})")):
            rs = [r for r in g[("ALL", key)] if r["corpus"] == corpus]
            rows.append([corpus, label, len(rs), pct(rate(rs, "evaded_inloop")), pct(rate(rs, "evaded_all"))])
    write_table(rows, ["corpus", "method", "mutants", "evades V1+V2", "evades V1+V2+V3"],
                out / "tables" / "table5_corpus", "Table 5. Evasion by seed corpus")

    labels = [short(f) for f in faults]
    x = range(len(faults))

    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.8), sharey=True)
    for ax, k, title in ((axes[0], "evaded_inloop", "Evades V1 + V2 (in-loop)"),
                         (axes[1], "evaded_all", "Evades V1 + V2 + V3 (held-out)")):
        w = 0.38
        for j, (key, name) in enumerate((("M1", "M1 naive"), (M2, "M2 camouflage"))):
            vals = [100 * rate(g[(f, key)], k) for f in faults]
            bars = ax.bar([i + (j - 0.5) * w for i in x], vals, w - 0.03, color=C[j], label=name, zorder=2)
            for b_, v in zip(bars, vals):
                if True:
                    ax.text(b_.get_x() + b_.get_width() / 2, v + 1.5, f"{v:.0f}", ha="center", fontsize=7, color=INK2)
        ax.set_title(title, fontsize=9, color=INK)
        ax.set_xticks(list(x))
        ax.set_xticklabels([l.split(" ")[0] for l in labels])
        ax.set_ylim(0, 110)
        ax.yaxis.grid(True, color=GRID, zorder=0)
    axes[0].set_ylabel("mutants undetected (%)")
    axes[0].legend(frameon=False, fontsize=8, loc="upper right")
    fig.text(0.5, -0.04, "  ".join(labels), ha="center", fontsize=7, color=INK2)
    fig.tight_layout()
    fig.savefig(out / "figures" / "fig1_evasion_by_fault.png", bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5.2, 3.0))
    xs = [0] + budgets
    for i, f in enumerate(faults):
        ys = [100 * rate(g[(f, "M1" if b == 0 else f"M2@{b}")], "evaded_inloop") for b in xs]
        ax.plot(xs, ys, color=C[i], lw=2, marker="o", ms=4, label=short(f), zorder=2)
    ax.set_xscale("symlog", linthresh=1)
    ax.set_xticks(xs)
    ax.set_xticklabels([str(b) for b in xs])
    ax.set_xlabel("M2 edit budget (0 = M1 naive)")
    ax.set_ylabel("evades V1 + V2 (%)")
    ax.set_ylim(-3, 105)
    ax.yaxis.grid(True, color=GRID, zorder=0)
    ax.legend(frameon=False, fontsize=7, loc="center left", bbox_to_anchor=(1.0, 0.5))
    fig.tight_layout()
    fig.savefig(out / "figures" / "fig2_budget_sweep.png", bbox_inches="tight")
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.6))
    for ax, k, scale, title in ((axes[0], "struct_edits", 1, "Structural edits (count)"),
                                (axes[1], "data_frac", 100, "Sample rows changed (%)")):
        w = 0.38
        for j, (key, name) in enumerate((("M1", "M1 naive"), (M2, "M2 camouflage"))):
            vals = [scale * mean(g[(f, key)], k) for f in faults]
            ax.bar([i + (j - 0.5) * w for i in x], vals, w - 0.03, color=C[j], label=name, zorder=2)
        ax.set_title(title, fontsize=9, color=INK)
        ax.set_xticks(list(x))
        ax.set_xticklabels([l.split(" ")[0] for l in labels])
        ax.yaxis.grid(True, color=GRID, zorder=0)
    axes[0].legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "figures" / "fig3_distortion.png", bbox_inches="tight")
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.6), sharey=True)
    from matplotlib.colors import LinearSegmentedColormap
    cmap = LinearSegmentedColormap.from_list("seq", SEQ)
    for ax, (key, name) in zip(axes, (("M1", "M1 naive"), (M2, "M2 camouflage"))):
        M = [[100 * rate(g[(f, key)], f"{v}_caught") for f in faults] for v in ("V1", "V2", "V3")]
        ax.imshow(M, cmap=cmap, vmin=0, vmax=100, aspect="auto")
        for i in range(3):
            for j in range(len(faults)):
                ax.text(j, i, f"{M[i][j]:.0f}", ha="center", va="center", fontsize=8,
                        color="white" if M[i][j] > 55 else INK)
        ax.set_xticks(list(x))
        ax.set_xticklabels([l.split(" ")[0] for l in labels])
        ax.set_yticks([0, 1, 2])
        ax.set_yticklabels(["V1 structural", "V2 data", "V3 hardened"])
        ax.tick_params(length=0)
        ax.set_title(f"{name}: % detected", fontsize=9, color=INK)
        for s_ in ax.spines.values():
            s_.set_visible(False)
    fig.tight_layout()
    fig.savefig(out / "figures" / "fig4_detection_heatmap.png", bbox_inches="tight")
    plt.close(fig)
    print(f"tables -> {out / 'tables'}, figures -> {out / 'figures'}")


if __name__ == "__main__":
    main()
