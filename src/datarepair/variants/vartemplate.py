"""Templates for Phase 3 (docs/PHASE3_STUDY.md, "Templates").

Fixed-width formats use the Phase 1 `shape_template`; variable-width formats use `var_template`,
which accepts several delimiter skeletons and a length range per field. Both also report which
output positions the template filled, with the fill character's share among supporting rows, so
that pipeline B can hand doubtful positions to a scorer.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from ..api import Repair
from ..baselines import MIN_SUPPORT, Template, _cls, learn_template

FIXED = ("date", "time", "isbn")
VARIABLE = ("url", "ipv4", "ipv6")


@dataclass(frozen=True)
class Filled:
    pos: int  # position in the output string
    share: float  # share of the supporting rows that carry the fill character there
    accepted: frozenset[str]  # accepted classes of the slot
    fixed: bool = False  # classes of `baselines._cls` (fixed width) or of `slot_class`

    def allows(self, c: str) -> bool:
        return (_cls(c) if self.fixed else slot_class(c)) in self.accepted


@dataclass(frozen=True)
class TemplateRepair:
    rows: list[str]
    flagged: list[bool]
    filled: list[tuple[Filled, ...]]


def slot_class(c: str) -> str:
    """Class of a character inside a field: digit, lower, upper, or the character itself."""
    if c.isdigit():
        return "d"
    if c.isalpha():
        return "l" if c.islower() else "u"
    return c


# ------------------------------------------------------------------ fixed width


def _align_fixed(row: str, t: Template, shares: Sequence[float]) -> tuple[str, list[Filled]]:
    """`baselines._align` (same output, tested), also reporting the filled output positions."""
    n, m = len(row), len(t.slots)
    inf = n + m + 1
    cost = [[inf] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            if i and j:
                sub = 0 if _cls(row[i - 1]) in t.slots[j - 1].accepted else 1
                cost[i][j] = min(cost[i][j], cost[i - 1][j - 1] + sub)
            if i:
                cost[i][j] = min(cost[i][j], cost[i - 1][j] + 1)
            if j:
                cost[i][j] = min(cost[i][j], cost[i][j - 1] + 1)
    out: list[tuple[str, int | None]] = []  # (character, slot index if filled)
    i, j = n, m
    while i or j:
        if i and j:
            ok = _cls(row[i - 1]) in t.slots[j - 1].accepted
            if cost[i][j] == cost[i - 1][j - 1] + (0 if ok else 1):
                out.append((row[i - 1], None) if ok else (t.slots[j - 1].fill, j - 1))
                i, j = i - 1, j - 1
                continue
        if i and cost[i][j] == cost[i - 1][j] + 1:
            i -= 1
        else:
            out.append((t.slots[j - 1].fill, j - 1))
            j -= 1
    out.reverse()
    filled = [Filled(p, shares[s], t.slots[s].accepted, fixed=True)
              for p, (_, s) in enumerate(out) if s is not None]
    return "".join(c for c, _ in out), filled


def fixed_template(rows: Sequence[str], teach: Sequence[str] | None = None) -> TemplateRepair:
    """`shape_template` learned on `teach` (default: the rows) and applied to `rows`."""
    teach = rows if teach is None else teach
    t = learn_template(teach)
    pool = [r for r in teach if len(r) == len(t.slots)]
    shares = [sum(r[i] == s.fill for r in pool) / len(pool) for i, s in enumerate(t.slots)]
    out, flagged, filled = [], [], []
    for row in rows:
        ok = t.conforms(row)
        rep, fl = (row, []) if ok else _align_fixed(row, t, shares)
        out.append(rep)
        flagged.append(not ok)
        filled.append(tuple(fl))
    return TemplateRepair(out, flagged, filled)


# ------------------------------------------------------------------ variable width


def split_row(row: str) -> tuple[str, list[str]]:
    """(delimiter string, fields): the fields lie between consecutive delimiters, maybe empty."""
    delims, fields, cur = [], [], []
    for c in row:
        if c.isalnum():
            cur.append(c)
        else:
            delims.append(c)
            fields.append("".join(cur))
            cur = []
    fields.append("".join(cur))
    return "".join(delims), fields


def skeleton(row: str) -> str:
    return split_row(row)[0]


@dataclass(frozen=True)
class Field:
    accepted: frozenset[str]
    lo: int
    hi: int
    fill: str  # modal accepted character ("" if the field is always empty)
    share: float  # share of the field's characters equal to `fill`

    def fits(self, text: str) -> bool:
        return self.lo <= len(text) <= self.hi and all(slot_class(c) in self.accepted
                                                      for c in text)


@dataclass(frozen=True)
class Skeleton:
    delims: str
    fields: tuple[Field, ...]
    count: int  # supporting rows


@dataclass(frozen=True)
class VarTemplate:
    skeletons: tuple[Skeleton, ...]  # most frequent first, then lexicographic

    def conforms(self, row: str) -> bool:
        delims, fields = split_row(row)
        return any(s.delims == delims and all(f.fits(x) for f, x in zip(s.fields, fields))
                   for s in self.skeletons)


def learn_var_template(rows: Sequence[str], min_support: float = MIN_SUPPORT) -> VarTemplate:
    by: dict[str, list[list[str]]] = {}
    for row in rows:
        delims, fields = split_row(row)
        by.setdefault(delims, []).append(fields)
    keep = {d: v for d, v in by.items() if len(v) / len(rows) >= min_support}
    if not keep:  # no skeleton reaches the support: keep the most frequent one
        d = min(by, key=lambda d: (-len(by[d]), d))
        keep = {d: by[d]}
    out = []
    for delims, members in keep.items():
        specs = []
        for k in range(len(delims) + 1):
            texts = [m[k] for m in members]
            chars = Counter("".join(texts))
            total = sum(chars.values())
            classes = Counter()
            for c, n in chars.items():
                classes[slot_class(c)] += n
            accepted = frozenset(c for c, n in classes.items() if n / total >= min_support)
            fill = max((c for c in chars if slot_class(c) in accepted),
                       key=lambda c: (chars[c], c), default="")
            # length range over the rows whose field uses accepted characters only
            lens = [len(x) for x in texts if all(slot_class(c) in accepted for c in x)]
            lens = lens or [len(x) for x in texts]
            specs.append(Field(accepted, min(lens), max(lens), fill,
                               chars[fill] / total if total else 0.0))
        out.append(Skeleton(delims, tuple(specs), len(members)))
    out.sort(key=lambda s: (-s.count, s.delims))
    return VarTemplate(tuple(out))


@dataclass(frozen=True)
class _Slot:
    delim: str | None  # a delimiter, or None for a field character
    field: Field | None
    optional: bool


def _slots(s: Skeleton) -> list[_Slot]:
    out: list[_Slot] = []
    for k, f in enumerate(s.fields):
        out += [_Slot(None, f, False)] * f.lo
        out += [_Slot(None, f, True)] * (f.hi - f.lo)
        if k < len(s.delims):
            out.append(_Slot(s.delims[k], None, False))
    return out


def _align_var(row: str, sk: Skeleton) -> tuple[int, str, list[Filled]]:
    """Minimum-cost alignment (unit costs; skipping an optional slot is free)."""
    slots = _slots(sk)
    n, m = len(row), len(slots)

    def match(c: str, s: _Slot) -> bool:
        return c == s.delim if s.delim is not None else slot_class(c) in s.field.accepted

    skip = [0 if s.optional else 1 for s in slots]
    inf = n + m + 1
    cost = [[inf] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            if i and j:
                sub = 0 if match(row[i - 1], slots[j - 1]) else 1
                cost[i][j] = min(cost[i][j], cost[i - 1][j - 1] + sub)
            if i:
                cost[i][j] = min(cost[i][j], cost[i - 1][j] + 1)
            if j:
                cost[i][j] = min(cost[i][j], cost[i][j - 1] + skip[j - 1])

    def fill(s: _Slot) -> tuple[str, Filled | None]:
        if s.delim is not None:
            return s.delim, None  # delimiters are restored exactly, never handed to a scorer
        return s.field.fill, Filled(0, s.field.share, s.field.accepted)

    out: list[tuple[str, Filled | None]] = []
    i, j = n, m
    while i or j:
        if i and j:
            ok = match(row[i - 1], slots[j - 1])
            if cost[i][j] == cost[i - 1][j - 1] + (0 if ok else 1):
                out.append((row[i - 1], None) if ok else fill(slots[j - 1]))
                i, j = i - 1, j - 1
                continue
        if j and cost[i][j] == cost[i][j - 1] + skip[j - 1]:
            if not slots[j - 1].optional:
                out.append(fill(slots[j - 1]))
            j -= 1
        else:
            i -= 1
    out.reverse()
    text, filled = [], []
    for c, f in out:
        if not c:
            continue
        if f is not None:
            filled.append(Filled(len(text), f.share, f.accepted))
        text.append(c)
    return cost[n][m], "".join(text), filled


def var_template(rows: Sequence[str], teach: Sequence[str] | None = None) -> TemplateRepair:
    """Learn the variable-width template on `teach` (default: the rows), apply it to `rows`."""
    vt = learn_var_template(rows if teach is None else teach)
    out, flagged, filled = [], [], []
    for row in rows:
        ok = vt.conforms(row)
        if ok:
            rep, fl = row, []
        else:
            # skeletons are ordered, so `min` breaks cost ties by frequency then delimiters
            _, rep, fl = min((_align_var(row, s) for s in vt.skeletons), key=lambda r: r[0])
        out.append(rep)
        flagged.append(not ok)
        filled.append(tuple(fl))
    return TemplateRepair(out, flagged, filled)


def template_repair(fmt: str, rows: Sequence[str],
                    teach: Sequence[str] | None = None) -> TemplateRepair:
    """The routed template of a format (a-priori routing by fixed or variable width)."""
    if fmt in FIXED:
        return fixed_template(rows, teach)
    if fmt in VARIABLE:
        return var_template(rows, teach)
    raise ValueError(f"no template routing for {fmt!r}")


def as_repair(t: TemplateRepair) -> Repair:
    return Repair(t.rows, t.flagged)
