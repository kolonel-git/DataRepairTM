"""Tables for the variant study report (docs/VARIANT_STUDY.md). Prints Markdown.

Usage: variant_report.py g1 FILE...      masked prediction: selection, G0, G1, calibration
       variant_report.py g2 FILE...      repair: delta selection, G2, damage
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

from datarepair.stats import damage_bound
from datarepair.variants.analysis import (
    FOLDS,
    bootstrap_ci,
    cluster,
    ece,
    exact_by_cluster,
    g1_records,
    g1_select,
    g2_select_delta,
    g2_test,
    load,
    paired,
    summary,
)

COUNTERS = ("modal", "wb_counter", "logreg")
FORMATS = ("date", "time", "isbn", "url", "ipv4", "ipv6")
MODES = ("db", "hard")


def split_heads(tasks):
    """V1/V3/V4 use the softmax heads; V2 is V1's models read through Helin's score."""
    out = []
    for t in tasks:
        h = t.get("heads", {})
        if "helin" not in h:
            out.append(t)
            continue
        out.append({**t, "heads": {k: v for k, v in h.items() if k != "helin"}})
        if t["scorer"] == "cotm":
            out.append({**t, "scorer": "cotm_helin", "heads": {"helin": h["helin"]}})
    return out


DS_KEY = ("mode", "fmt", "level", "seed", "fold")


def same_datasets(ref, recs):
    """Comparator records restricted to the datasets the other method was run on."""
    have = {tuple(r[k] for k in DS_KEY) for r in recs}
    return [r for r in ref if tuple(r[k] for k in DS_KEY) in have]


def fmt_ci(m, lo, hi, n=None):
    return f"{m:+.3f} [{lo:+.3f}, {hi:+.3f}]" + (f" n={n}" if n is not None else "")


def g1(paths):
    tasks = load(paths)
    tasks = split_heads(tasks)
    scorers = sorted({t["scorer"] for t in tasks}, key=lambda s: (s not in COUNTERS, s))
    choice = {s: g1_select(tasks, s) for s in scorers}
    recs = {s: g1_records(tasks, s, choice[s]) for s in scorers}
    fmts = [f for f in FORMATS if any(r["fmt"] == f for r in recs[scorers[0]])]

    print("## Selection (dev fold -> configuration, head)\n")
    print("| scorer | chosen on A | chosen on B |\n|---|---|---|")
    for s in scorers:
        print(f"| {s} | {choice[s]['A']} | {choice[s]['B']} |")

    print("\n## Masked prediction on clean characters (cross-fitted test folds)\n")
    print("Mean per-character log-loss (nats) and top-1 accuracy, cluster mean over originals.\n")
    print("| scorer | " + " | ".join(f"{f} {m}" for f in fmts for m in MODES) + " |")
    print("|---|" + "---|" * (len(fmts) * len(MODES)))
    for s in scorers:
        ll = cluster(recs[s])
        t1 = cluster(recs[s], "top1")
        cells = []
        for f in fmts:
            for m in MODES:
                a = [v for k, v in ll.items() if k[:2] == (f, m)]
                b = [v for k, v in t1.items() if k[:2] == (f, m)]
                cells.append(f"{sum(a) / len(a):.3f} / {sum(b) / len(b):.3f}" if a else "-")
        print(f"| {s} | " + " | ".join(cells) + " |")

    print("\n## G0: context gain of the counter (wb_counter minus modal log-loss)\n")
    print("Negative = context helps. 95% CI, bootstrap over originals.\n")
    print("| format | db | hard |\n|---|---|---|")
    for f in fmts:
        cells = []
        for m in MODES:
            def keep(r, f=f, m=m):
                return r["fmt"] == f and r["mode"] == m
            cells.append(fmt_ci(*paired(cluster(recs["wb_counter"], keep=keep),
                                        cluster(recs["modal"], keep=keep))))
        print(f"| {f} | " + " | ".join(cells) + " |")

    print("\n## G1: each TM minus the best counting comparator (per dev-fold choice)\n")
    best = {}
    for f in FOLDS:
        dev_ll = {}
        for s in COUNTERS:
            c, h = choice[s][f]
            tot = [0.0, 0]
            for t in tasks:
                if (t["scorer"] == s and t["fold"] == f and t["config"] == c and t["rate"] == 0.3
                        and t["seed"] in (1, 2, 3)):
                    tot[0] += sum(r["ll"] for r in t["heads"][h]["rows"])
                    tot[1] += sum(r["n"] for r in t["heads"][h]["rows"])
            dev_ll[s] = tot[0] / tot[1]
        best[f] = min(dev_ll, key=dev_ll.get)
    print(f"Best counter chosen on dev: A -> {best['A']}, B -> {best['B']}.\n")
    ref = [r for f in FOLDS for r in recs[best[f]] if r["fold"] == FOLDS[1 - FOLDS.index(f)]]
    tms = [s for s in scorers if s not in COUNTERS]
    for metric, num in (("log-loss (negative = TM better)", "ll"),
                        ("top-1 accuracy (positive = TM better)", "top1")):
        print(f"\n### {metric}\n")
        print("| TM | " + " | ".join(f"{f} {m}" for f in fmts for m in MODES) + " | pooled |")
        print("|---|" + "---|" * (len(fmts) * len(MODES) + 1))
        for s in tms + [c for c in COUNTERS if c not in set(best.values())]:
            rs = same_datasets(ref, recs[s])
            cells = []
            for f in fmts:
                for m in MODES:
                    def keep(r, f=f, m=m):
                        return r["fmt"] == f and r["mode"] == m
                    cells.append(fmt_ci(*paired(cluster(recs[s], num, keep=keep),
                                                cluster(rs, num, keep=keep))[:3]))
            cells.append(fmt_ci(*paired(cluster(recs[s], num), cluster(rs, num))[:3]))
            print(f"| {s} | " + " | ".join(cells) + " |")

    print("\n### Each TM against each counting comparator (per format, both modes pooled)\n")
    print("Log-loss difference, TM minus comparator; negative = TM better.\n")
    print("| TM | comparator | " + " | ".join(fmts) + " | pooled |")
    print("|---|---|" + "---|" * (len(fmts) + 1))
    for s in tms:
        for c in COUNTERS:
            rc = same_datasets(recs[c], recs[s])
            cells = []
            for f in fmts:
                def keep(r, f=f):
                    return r["fmt"] == f
                cells.append(fmt_ci(*paired(cluster(recs[s], keep=keep),
                                            cluster(rc, keep=keep))[:3]))
            cells.append(fmt_ci(*paired(cluster(recs[s]), cluster(rc))[:3]))
            print(f"| {s} | {c} | " + " | ".join(cells) + " |")

    print("\n### By character type, pooled over formats and modes (log-loss difference)\n")
    print("| TM | digit | letter | other |\n|---|---|---|---|")
    for s in tms:
        cells = []
        for ct in ("digit", "letter", "other"):
            a = cluster(recs[s], f"ll_{ct}", f"n_{ct}")
            b = cluster(same_datasets(ref, recs[s]), f"ll_{ct}", f"n_{ct}")
            k = a.keys() & b.keys()
            cells.append(fmt_ci(*bootstrap_ci({x: a[x] - b[x] for x in k})[:3]) if k else "-")
        print(f"| {s} | " + " | ".join(cells) + " |")

    print("\n## Calibration (ECE, 15 bins, cross-fitted)\n")
    print("| scorer | ECE of the selected head | head |\n|---|---|---|")
    for s in scorers:
        note = "Helin score" if s == "cotm_helin" else ("softmax" if s not in COUNTERS else "-")
        print(f"| {s} | {ece(tasks, s, choice[s]):.3f} | {note} |")

    print("\n## Cost\n")
    print("| scorer | config | fit s per dataset (5 folds) | total s per dataset | model size |")
    print("|---|---|---|---|---|")
    agg = defaultdict(lambda: [0.0, 0.0, 0, []])
    for t in tasks:
        if t["rate"] != 0.3:
            continue
        a = agg[(t["scorer"], t["config"])]
        a[0] += t["fit_seconds"]
        a[1] += t["seconds"]
        a[2] += 1
        if t.get("model_size") is not None:
            a[3].append(t["model_size"])
    for (s, c), a in sorted(agg.items()):
        size = f"{sum(a[3]) / len(a[3]):.0f}" if a[3] else "-"
        print(f"| {s} | {c} | {a[0] / a[2]:.1f} | {a[1] / a[2]:.1f} | {size} |")


def g2(paths):
    tasks = load(paths)
    by = defaultdict(list)
    for t in tasks:
        by[(t["scorer"], t["head"])].append(t)
    test = {}
    print("## Abstention margin chosen on dev\n")
    print("| scorer | head | delta on A | delta on B |\n|---|---|---|---|")
    for (s, h), ts in sorted(by.items()):
        d = g2_select_delta(ts)
        test[(s, h)] = g2_test(ts, d)
        print(f"| {s} | {h} | {d['A']} | {d['B']} |")

    print("\n## Repair on cross-fitted test folds (pooled over formats, modes, levels)\n")
    print("| scorer | head | repair_exact | damage | detect_f1 | row_accuracy |")
    print("|---|---|---|---|---|---|")
    for k, recs in sorted(test.items()):
        s = summary(recs)
        print(f"| {k[0]} | {k[1]} | {s['repair_exact']:.3f} | {s['damage_rate']:.3f} | "
              f"{s['detect_f1']:.3f} | {s['row_accuracy']:.3f} |")

    print("\n## repair_exact by format and mode\n")
    keys = sorted(test)
    fmts = [f for f in FORMATS if any(r["fmt"] == f for r in test[keys[0]])]
    print("| scorer | " + " | ".join(f"{f} {m}" for f in fmts for m in MODES) + " |")
    print("|---|" + "---|" * (len(fmts) * len(MODES)))
    for k in keys:
        cells = []
        for f in fmts:
            for m in MODES:
                sub = [r for r in test[k] if r["fmt"] == f and r["mode"] == m]
                s = summary(sub) if sub else None
                cells.append(f"{s['repair_exact']:.2f} / {s['damage_rate']:.2f}" if s else "-")
        print(f"| {k[0]} {k[1]} | " + " | ".join(cells) + " |")

    print("\n## G2: repair_exact difference vs each comparator, per level and mode\n")
    print("Mean [95% CI], bootstrap over originals. NI: lower > -0.05. SUP: lower > 0.\n")
    refs = [k for k in keys if k[0] in COUNTERS + ("shape_template",)]
    tms = [k for k in keys if k not in refs]
    for tm in tms:
        print(f"\n### {tm[0]} ({tm[1]})\n")
        print("| comparator | level | mode | diff [CI] | NI | SUP |\n|---|---|---|---|---|---|")
        for ref in refs:
            for lv in ("single", "double", "triple"):
                for m in MODES + ("both",):
                    def keep(r, lv=lv, m=m):
                        return r["level"] == lv and (m == "both" or r["mode"] == m)
                    a = exact_by_cluster(test[tm], keep)
                    b = exact_by_cluster(same_datasets(test[ref], test[tm]), keep)
                    if not a:
                        continue
                    mean, lo, hi, _ = paired(a, b)
                    print(f"| {ref[0]} | {lv} | {m} | {fmt_ci(mean, lo, hi)} | "
                          f"{'yes' if lo > -0.05 else 'no'} | {'yes' if lo > 0 else 'no'} |")

    print("\n## Damage on clean rows, pooled per level (limit 0.02, upper bound 0.04)\n")
    print("| scorer | level | damage | upper (bootstrap) | upper (CP) | passes |")
    print("|---|---|---|---|---|---|")
    for k in keys:
        for lv in ("single", "double", "triple"):
            recs = [r for r in test[k] if r["level"] == lv]
            d = damage_bound(recs, n_boot=2000)
            print(f"| {k[0]} {k[1]} | {lv} | {d['damage']:.3f} | {d['upper_bootstrap']:.3f} | "
                  f"{d['upper_clopper_pearson']:.3f} | {d['passes']} |")


if __name__ == "__main__" and sys.argv[1] in ("g1", "g2"):
    {"g1": g1, "g2": g2}[sys.argv[1]]([Path(p) for p in sys.argv[2:]])


def confirm(paths):
    """Confirmation on ipv4/ipv6: configurations and abstention parameters frozen on the
    development formats' dev folds, scored once on the confirmation datasets."""
    from datarepair.variants.analysis import OTHER, g2_outcomes

    dev = split_heads(load([p for p in paths if "confirm" not in p.name]))
    conf = split_heads(load([p for p in paths if "confirm" in p.name]))
    g1d = [t for t in dev if t["stage"] == "g1"]
    g1c = [t for t in conf if t["stage"] == "g1"]
    scorers = sorted({t["scorer"] for t in g1c}, key=lambda s: (s not in COUNTERS, s))
    print("## Confirmation: masked prediction (ipv4, ipv6; frozen configurations)\n")
    print("| scorer | " + " | ".join(f"{f} {m}" for f in ("ipv4", "ipv6") for m in MODES)
          + " | pooled log-loss |")
    print("|---|" + "---|" * 5)
    recs = {}
    for s in scorers:
        recs[s] = g1_records(g1c, s, g1_select(g1d, s))
        ll = cluster(recs[s])
        t1 = cluster(recs[s], "top1")
        cells = []
        for f in ("ipv4", "ipv6"):
            for m in MODES:
                a = [v for k, v in ll.items() if k[:2] == (f, m)]
                b = [v for k, v in t1.items() if k[:2] == (f, m)]
                cells.append(f"{sum(a) / len(a):.3f} / {sum(b) / len(b):.3f}" if a else "-")
        cells.append(f"{sum(ll.values()) / len(ll):.3f}")
        print(f"| {s} | " + " | ".join(cells) + " |")
    print("\n### TM minus logistic regression (log-loss; negative = TM better)\n")
    print("| TM | ipv4 | ipv6 | pooled |\n|---|---|---|---|")
    for s in scorers:
        if s in COUNTERS:
            continue
        rc = same_datasets(recs["logreg"], recs[s])
        cells = []
        for f in ("ipv4", "ipv6"):
            def keep(r, f=f):
                return r["fmt"] == f
            cells.append(fmt_ci(*paired(cluster(recs[s], keep=keep), cluster(rc, keep=keep))[:3]))
        cells.append(fmt_ci(*paired(cluster(recs[s]), cluster(rc))[:3]))
        print(f"| {s} | " + " | ".join(cells) + " |")

    g2d = [t for t in dev if t["stage"] == "g2" and t.get("repair") == "v2"]
    g2c = [t for t in conf if t["stage"] == "g2" and t.get("repair") == "v2"]
    print("\n## Confirmation: repair, revised search (descriptive; failed sanity gate)\n")
    print("| scorer | head | repair_exact | damage | detect_f1 | row_accuracy |")
    print("|---|---|---|---|---|---|")
    keys = sorted({(t["scorer"], t["head"]) for t in g2c})
    for s, h in keys:
        d = g2_select_delta([t for t in g2d if t["scorer"] == s and t["head"] == h])
        out = []
        for f in FOLDS:
            out += g2_outcomes([t for t in g2c if t["scorer"] == s and t["head"] == h
                                and t["fold"] == f], d[OTHER[f]])
        sm = summary(out)
        print(f"| {s} | {h} | {sm['repair_exact']:.3f} | {sm['damage_rate']:.3f} | "
              f"{sm['detect_f1']:.3f} | {sm['row_accuracy']:.3f} |")


if __name__ == "__main__" and sys.argv[1] == "confirm":
    confirm([Path(p) for p in sys.argv[2:]])


def seeds(paths):
    """TM-seed spread of the selected V1 configuration (same head, both test folds)."""
    tasks = load(paths)
    lr = [t for t in tasks if t["scorer"] == "logreg" and t["config"] == "C1" and t["rate"] == 0.3]
    ref = [{**r, **{k: t[k] for k in DS_KEY}} for t in lr for r in t["heads"]["logp"]["rows"]]
    print("| TM seed | head | log-loss | top-1 | minus logreg (log-loss) |\n|---|---|---|---|---|")
    for sd in (1, 2, 3):
        for head in ("softmax_k0.5", "helin"):
            cfg = f"clauses2000_maxlit32_seed{sd}"
            ts = [t for t in tasks if t["scorer"] == "cotm" and t["config"] == cfg
                  and t["rate"] == 0.3]
            if not ts:
                continue
            recs = [{**r, **{k: t[k] for k in DS_KEY}} for t in ts for r in t["heads"][head]["rows"]]
            ll, t1 = cluster(recs), cluster(recs, "top1")
            d = paired(ll, cluster(same_datasets(ref, recs)))
            print(f"| {sd} | {head} | {sum(ll.values()) / len(ll):.3f} | "
                  f"{sum(t1.values()) / len(t1):.3f} | {fmt_ci(*d[:3])} |")


if __name__ == "__main__" and sys.argv[1] == "seeds":
    seeds([Path(p) for p in sys.argv[2:]])
