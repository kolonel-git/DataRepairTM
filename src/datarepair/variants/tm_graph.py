"""V4: Graph Tsetlin Machine (cair/GraphTsetlinMachine, CUDA) as a masked character scorer.

One graph per example: one node per character of the row, edges `L` and `R` to the neighbours.
Node properties: `C:<char>` and `K:<class>` (not on the target node), `S:<pos from start>`,
`E:<pos from end>`, and `MASK` on the target node. Clauses are evaluated with message passing of
the given depth, so a clause can combine the target node with properties of nodes reached
through `L`/`R` edges. Runs only where pycuda and a CUDA device exist (WSL here).
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .features import CLASSES, POS_CLAMP, char_class
from .scorers import Scorer, register

HV_SIZE, HV_BITS = 1024, 2
MSG_SIZE, MSG_BITS = 256, 2


class GraphTM(Scorer):
    kind = "sums"

    def _symbols(self) -> list[str]:
        return ([f"C:{c}" for c in self.enc.alphabet] + [f"K:{k}" for k in CLASSES]
                + [f"S:{i}" for i in range(POS_CLAMP + 1)]
                + [f"E:{i}" for i in range(POS_CLAMP + 1)] + ["MASK"])

    def _graphs(self, rows: Sequence[str], init=None):
        from GraphTsetlinMachine.graphs import Graphs

        items = [(r, i) for r in rows for i in range(len(r))]
        if init is None:
            np.random.seed(self.params.get("seed", 1))  # hypervector draw; GPU RNG not seeded
            g = Graphs(len(items), symbols=self._symbols(), hypervector_size=HV_SIZE,
                       hypervector_bits=HV_BITS)
        else:
            g = Graphs(len(items), init_with=init)
        for k, (r, _) in enumerate(items):
            g.set_number_of_graph_nodes(k, len(r))
        g.prepare_node_configuration()
        for k, (r, _) in enumerate(items):
            n = len(r)
            for j in range(n):
                g.add_graph_node(k, j, (j > 0) + (j < n - 1))
        g.prepare_edge_configuration()
        for k, (r, t) in enumerate(items):
            n = len(r)
            for j in range(n):
                if j > 0:
                    g.add_graph_node_edge(k, j, j - 1, "L")
                if j < n - 1:
                    g.add_graph_node_edge(k, j, j + 1, "R")
                g.add_graph_node_property(k, j, f"S:{min(j, POS_CLAMP)}")
                g.add_graph_node_property(k, j, f"E:{min(n - 1 - j, POS_CLAMP)}")
                if j == t:
                    g.add_graph_node_property(k, j, "MASK")
                else:
                    g.add_graph_node_property(k, j, f"C:{r[j]}")
                    g.add_graph_node_property(k, j, f"K:{char_class(r[j])}")
        g.encode()
        return g

    def fit(self, rows: Sequence[str]) -> GraphTM:
        import GraphTsetlinMachine.tm as gtm

        p = self.params
        # The library's default grid (832 x 128 threads) assumes more random-number states than
        # pycuda allocates on a small GPU (24 SMs: 24,576), so threads would read past them.
        states = gtm.g.generators_per_block * gtm.g.block_count
        self.T = p["clauses"] // 5
        self.train_graphs = self._graphs(rows)
        y = self.enc.targets(rows)
        self.tm = gtm.MultiClassGraphTsetlinMachine(
            p["clauses"], self.T, p.get("s", 5.0), depth=p["depth"], message_size=MSG_SIZE,
            message_bits=MSG_BITS, max_included_literals=p.get("maxlit", 32),
            grid=(states // 128, 1, 1), block=(128, 1, 1))
        self.tm.fit(self.train_graphs, y, epochs=p.get("epochs", 15), incremental=True)
        self.size = None
        return self

    def raw_ctxs(self, rows: Sequence[str]) -> np.ndarray:
        if not rows:
            return np.zeros((0, self.enc.n_classes))
        cs = np.asarray(self.tm.score(self._graphs(rows, init=self.train_graphs)), float)
        out = np.full((len(cs), self.enc.n_classes), -float(self.T))
        out[:, : cs.shape[1]] = cs  # classes above the largest training target never voted
        return out

    def raw(self, rows: Sequence[str]) -> list[np.ndarray]:
        flat = self.raw_ctxs(rows)
        bounds = np.cumsum([0, *(len(r) for r in rows)])
        return [flat[bounds[i]:bounds[i + 1]] for i in range(len(rows))]


register("gtm", GraphTM, [
    {"clauses": c, "depth": d, "seed": 1} for c in (500, 2000) for d in (1, 2)
])
