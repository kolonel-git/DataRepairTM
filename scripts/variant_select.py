"""Print the stage-2 (repair) task triples chosen on the dev folds for the given scorers.

Usage: variant_select.py FILE... -- SCORER...
Prints `scorer=config=head` once per distinct choice across dev folds A and B. V2 (`cotm_helin`)
is V1's models read through the Helin head.
"""

from __future__ import annotations

import sys
from pathlib import Path

from datarepair.variants.analysis import g1_select, load

sys.path.insert(0, str(Path(__file__).parent))
from variant_report import split_heads

if __name__ == "__main__":
    i = sys.argv.index("--")
    tasks = split_heads(load([Path(p) for p in sys.argv[1:i]]))
    out = []
    for s in sys.argv[i + 1:]:
        ch = g1_select(tasks, s)
        base = "cotm" if s == "cotm_helin" else s
        for f in ("A", "B"):
            c, h = ch[f]
            t = f"{base}={c}={h}"
            print(f"# {s} chosen on {f}: {c} {h}", file=sys.stderr)
            if t not in out:
                out.append(t)
    print(" ".join(out))
