"""Post hoc diagnostic for docs/PHASE3_RESULTS.md: surprisal at clean and damaged characters.

DB, single level, seed 1, p = 0.3, all formats, both folds. Not part of the pre-registration.
"""

import sys

sys.path.insert(0, "scripts")
import numpy as np
import phase3_run as run

from datarepair.metrics import edit_positions

tot = {}
for fmt in run.FORMATS:
    for fold_name in ("A", "B"):
        t = {
            "mode": "db",
            "fmt": fmt,
            "level": "single",
            "rate": 0.3,
            "seed": 1,
            "fold": fold_name,
            "pools": "results/phase3/pools",
        }
        ds, rows, alphabet, fold = run._data(t)
        for name in ("cotm", "wb_counter", "logreg"):
            for k in range(5):
                s = run._scorer(
                    {**t, "scorer": name}, alphabet, [r for r, f in zip(rows, fold) if f != k], k
                )
                test = [i for i in range(len(rows)) if fold[i] == k and rows[i]]
                s.add([rows[i] for i in test])
                for i in test:
                    sur = -s.obs(rows[i])
                    bad = edit_positions(rows[i], ds.clean[i]) if rows[i] != ds.clean[i] else set()
                    top = set(np.argsort(-sur, kind="stable")[:3].tolist())
                    a = tot.setdefault(name, [[], [], 0, 0])
                    for p, v in enumerate(sur):
                        a[1 if p in bad else 0].append(float(v))
                    if bad:
                        a[2] += bool(bad & top)
                        a[3] += 1
print("scorer | mean surprisal clean chars | damaged chars | damaged position in top 3")
for n, (c, b, hit, m) in tot.items():
    print(n, round(np.mean(c), 2), round(np.mean(b), 2), f"{hit}/{m}")
