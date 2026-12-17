"""Build docs/report/DataRepairTM_mentor_report.html. Numbers are copied from docs/*_RESULTS.md,
docs/BASELINES.md, docs/PHASE3_TABLES.md, docs/RULE_STUDY.md and docs/CALIBRATION_TABLES.md."""

from __future__ import annotations

from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs/report/DataRepairTM_mentor_report.html"
BLUE, ORANGE, GREY, INK, MUTED, LINE = "#2a78d6", "#eb6834", "#a8a8a2", "#1a1a19", "#5f5e58", "#d9d8d2"

CSS = """
@page { size: A4; margin: 17mm 16mm; }
body { font-family: "Segoe UI", Arial, sans-serif; color: #1a1a19; font-size: 10.2pt;
  line-height: 1.45; margin: 0; }
h1 { font-size: 23pt; margin: 0 0 4pt; } h2 { font-size: 15pt; margin: 16pt 0 6pt;
  border-bottom: 2px solid #2a78d6; padding-bottom: 3pt; break-after: avoid; }
h3 { font-size: 11.5pt; margin: 11pt 0 4pt; break-after: avoid; }
p { margin: 4pt 0 7pt; } ul, ol { margin: 4pt 0 8pt; padding-left: 17pt; }
table { border-collapse: collapse; width: 100%; margin: 5pt 0 8pt; font-size: 9.3pt;
  break-inside: avoid; }
th, td { border-bottom: 1px solid #d9d8d2; padding: 3pt 6pt; text-align: left;
  vertical-align: top; }
th { background: #f3f3f0; } td.n, th.n { text-align: right; font-variant-numeric: tabular-nums; }
figure { margin: 7pt 0 9pt; break-inside: avoid; } figcaption { font-size: 8.6pt; color: #5f5e58; }
svg { width: 100%; height: auto; display: block; }
.box { border-left: 3px solid #2a78d6; background: #f3f7fd; padding: 6pt 10pt; margin: 7pt 0;
  break-inside: avoid; }
.warn { border-color: #eb6834; background: #fdf4ee; }
.meta { color: #5f5e58; font-size: 9.5pt; } .mono { font-family: Consolas, monospace; }
.new { break-before: page; }
"""


def svg(w, h, body, label):
    return (f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{escape(label)}" '
            f'font-family="Segoe UI, Arial" font-size="12">{body}</svg>')


def text(x, y, s, size=12, anchor="start", color=INK, weight=400):
    return (f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{color}" '
            f'font-weight="{weight}">{escape(s)}</text>')


def figure(content, caption):
    return f"<figure>{content}<figcaption>{caption}</figcaption></figure>"


def node(x, y, w, h, title, sub=(), stroke=BLUE, fill="#ffffff"):
    out = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{fill}" '
           f'stroke="{stroke}" stroke-width="1.5"/>')
    out += text(x + w / 2, y + 18, title, 12, "middle", INK, 600)
    for i, s in enumerate(sub):
        out += text(x + w / 2, y + 35 + 14 * i, s, 10.5, "middle", MUTED)
    return out


def arrow(x1, y1, x2, y2):
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{MUTED}" stroke-width="1.5" '
            f'marker-end="url(#a)"/>')


DEFS = (f'<defs><marker id="a" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" '
        f'markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z" fill="{MUTED}"/></marker></defs>')


def flow(steps, label, h=74):
    n, gap = len(steps), 18
    w = (700 - gap * (n - 1)) / n
    body = DEFS
    for i, (title, sub) in enumerate(steps):
        x = i * (w + gap)
        body += node(x + 1, 2, w - 2, h - 4, title, sub)
        if i:
            body += arrow(x - gap + 1, h / 2, x, h / 2)
    return svg(700, h, body, label)


def bars(groups, series, label, vmax, fmt="{:.2f}", ref=None):
    """Horizontal grouped bars. groups: [(name, [values])]; series: [(name, colour)];
    ref: {group index: (value, text)} drawn as a dashed marker."""
    left, width, bh = 150, 480, 13
    y, body = 4, ""
    if len(series) > 1:
        x = left
        for name, colour in series:
            body += f'<rect x="{x}" y="{y}" width="11" height="11" rx="2" fill="{colour}"/>'
            body += text(x + 16, y + 10, name, 11)
            x += 30 + 6.2 * len(name)
        y += 22
    for gi, (name, values) in enumerate(groups):
        top = y
        body += text(left - 8, y + (bh + 2) * len(values) / 2 + 3, name, 11, "end")
        for v, (_, colour) in zip(values, series):
            length = max(width * v / vmax, 1)
            body += f'<rect x="{left}" y="{y}" width="{length:.1f}" height="{bh}" rx="3" fill="{colour}"/>'
            body += text(left + length + 5, y + bh - 2.5, fmt.format(v), 10.5, color=MUTED)
            y += bh + 2
        if ref and gi in ref:
            value, note = ref[gi]
            x = left + width * value / vmax
            body += (f'<line x1="{x:.1f}" y1="{top - 3}" x2="{x:.1f}" y2="{y + 1}" stroke="{INK}" '
                     f'stroke-width="1.5" stroke-dasharray="4 3"/>')
            body += text(x + 4, y + 9, note, 9.5, color=INK)
            y += 8
        y += 9
    body += f'<line x1="{left}" y1="2" x2="{left}" y2="{y - 6}" stroke="{LINE}"/>'
    return svg(700, y, body, label)


def diverging(rows, label, lo, hi):
    """Signed differences with intervals. rows: [(name, value, low, high)]."""
    left, width, y = 190, 470, 24

    def sx(v):
        return left + width * (v - lo) / (hi - lo)

    body = text(sx(0) - 6, 12, "TM better (negative)", 10.5, "end", BLUE, 600)
    body += text(sx(0) + 6, 12, "TM worse (positive)", 10.5, "start", ORANGE, 600)
    for name, v, a, b in rows:
        colour = BLUE if v < 0 else ORANGE
        body += text(left - 10, y + 11, name, 11, "end")
        body += (f'<rect x="{min(sx(0), sx(v)):.1f}" y="{y}" width="{abs(sx(v) - sx(0)):.1f}" '
                 f'height="14" rx="3" fill="{colour}"/>')
        body += (f'<line x1="{sx(a):.1f}" y1="{y + 7}" x2="{sx(b):.1f}" y2="{y + 7}" '
                 f'stroke="{INK}" stroke-width="1.5"/>')
        tx = sx(max(b, 0)) + 6
        body += text(tx, y + 11, f"{v:+.3f}", 10.5, color=MUTED)
        y += 24
    body += f'<line x1="{sx(0):.1f}" y1="18" x2="{sx(0):.1f}" y2="{y}" stroke="{INK}"/>'
    return svg(700, y + 4, body, label)


def table(head, rows, numeric_from=1):
    def cell(tag, i, v):
        cls = ' class="n"' if i >= numeric_from else ""
        return f"<{tag}{cls}>{v}</{tag}>"

    out = "<table><tr>" + "".join(cell("th", i, v) for i, v in enumerate(head)) + "</tr>"
    for r in rows:
        out += "<tr>" + "".join(cell("td", i, v) for i, v in enumerate(r)) + "</tr>"
    return out + "</table>"


# ------------------------------------------------------------------ diagrams


def tm_diagram():
    body = DEFS
    body += text(2, 14, "Hidden character in  2063-1_-06", 12.5, weight=600)
    body += node(2, 28, 190, 138, "1. Yes/no facts", ["left character is '1' ✓",
                 "right character is '-' ✓", "7th from the start ✓",
                 "right neighbour is a letter ✗", "(each fact and its negation)"])
    body += node(236, 28, 230, 138, "2. Clauses (AND-rules)", ["IF 7th AND right is '-'",
                 "IF left is '1' AND NOT", "right is a letter", "... about 2,000 of them",
                 "each votes for / against"], fill="#f3f7fd")
    body += node(510, 28, 188, 138, "3. Summed votes", ["'0'  ▇▇▇▇▇▇", "'1'  ▇▇▇▇",
                 "'2'  ▇▇▇", "'-'  ▇", "highest wins; softmax"], stroke=ORANGE)
    body += arrow(193, 97, 234, 97) + arrow(467, 97, 508, 97)
    body += text(350, 186, "Training: after each example, facts are added to or dropped from "
                 "clauses by reward and penalty (no gradients).", 11, "middle", MUTED)
    return svg(700, 196, body, "How a Tsetlin Machine predicts a hidden character")


def llm_diagram():
    body = DEFS
    body += text(2, 14, "Tsetlin Machine (what we built)", 12.5, weight=600)
    body += node(2, 22, 190, 62, "50 rows of one dataset", ["nothing else"])
    body += node(250, 22, 190, 62, "Train from zero", ["AND-rules + vote weights"])
    body += node(498, 22, 200, 62, "Probability per character", ["rules can be printed"])
    body += arrow(193, 53, 248, 53) + arrow(441, 53, 496, 53)
    body += text(2, 112, "Large language model (not run in this project)", 12.5, weight=600)
    body += node(2, 120, 190, 62, "Web-scale text", ["training done in advance"], ORANGE)
    body += node(250, 120, 190, 62, "Pretrained network", ["billions of weights"], ORANGE)
    body += node(498, 120, 200, 62, "Text out", ["given rows in a prompt"], ORANGE)
    body += arrow(193, 151, 248, 151) + arrow(441, 151, 496, 151)
    return svg(700, 188, body, "Tsetlin Machine compared with a large language model")


def timeline():
    phases = [("0 Harness", "done", BLUE), ("1 Baselines", "bar set", BLUE),
              ("2 First TM", "negative", ORANGE), ("2b Variants", "gates failed", ORANGE),
              ("2c Fresh test", "fail", ORANGE), ("3 Repair", "fail", ORANGE),
              ("Follow-ups", "rules, calibration", ORANGE)]
    w, body = 700 / len(phases), DEFS
    for i, (name, res, colour) in enumerate(phases):
        body += node(i * w + 4, 2, w - 10, 52, name, [res], colour)
        if i:
            body += arrow(i * w - 6, 28, i * w + 3, 28)
    return svg(700, 58, body, "Phases and their outcomes")


def repair_diagram():
    body = DEFS
    body += node(2, 62, 130, 56, "Damaged rows", ["no labels"])
    body += node(186, 4, 330, 66, "A: learned damage model", [
        "try edits at the 3 most surprising positions", "edit if 'damaged' explains row better"])
    body += node(186, 110, 330, 66, "B: template fill", [
        "align row to the usual shape", "scorer fills doubtful positions"])
    body += node(570, 62, 128, 56, "Repaired rows", ["scored once"])
    body += arrow(133, 82, 184, 45) + arrow(133, 98, 184, 140)
    body += arrow(517, 45, 568, 82) + arrow(517, 140, 568, 98)
    body += text(351, 94, "A+T: A, only on rows the template flags", 11, "middle", MUTED)
    return svg(700, 182, body, "The repair pipelines of Phase 3")


# ------------------------------------------------------------------ report


def build() -> str:
    two = [("Tsetlin Machine", BLUE), ("Best comparator", ORANGE)]
    s = []
    a = s.append
    a("""<h1>Learning a data format with a Tsetlin Machine, to repair corrupted records</h1>
<p class="meta">DataRepairTM &middot; progress report to my mentor &middot; [Your name] &middot; 14 December 2026</p>""")

    a("<h2>1. Summary</h2>")
    a("""<p><b>Question.</b> Given only a dataset in which some rows are corrupted (no labels, no
grammar, no validator), can a Tsetlin Machine (TM) learn the format and restore the damaged rows,
and do so at least as well as simple methods?</p>
<p><b>Answer so far: no.</b> A TM can learn more than position counting where the data has context
patterns, but it did not reliably beat logistic regression on the same inputs, and it did not repair
competitively.</p>""")
    a(table(["Test", "Key number", "Outcome"], [
        ["Simple template baseline, one change per row (date / time / ISBN)",
         "0.59 / 0.51 / 0.42 exact", "the bar"],
        ["First TM (Phase 2)", "identical to a counter on 13,500 of 13,500 rows", "negative"],
        ["Best TM variant vs logistic regression (guessing)", "+0.083 nats worse", "gate failed"],
        ["Fresh formats: JSON / C (guessing)", "&minus;0.102 (TM better) / +0.075 (TM worse)", "fail"],
        ["Repair test (Phase 3), one change per row",
         "TM 0.000 vs 0.173 exact", "fail"],
        ["Follow-up: calibrated TM, two dev halves", "0.103 / 0.071 (needed 0.094 / 0.125)",
         "fail"]], numeric_from=9))
    a(timeline())

    a("<h2>2. Problem and approach</h2>")
    a("""<p>Records that break their format are normally discarded. Repairing them usually needs a
written specification. The idea tested here: most rows are clean, so the majority pattern is the
specification. The method must detect bad rows, locate wrong characters and restore the original,
without damaging clean rows.</p>""")
    a(figure(flow([("Mixed dataset", ["clean + corrupted"]), ("Learn signature", ["from the rows"]),
                   ("Detect", ["which rows"]), ("Locate", ["which characters"]),
                   ("Repair", ["exact original"])], "Pipeline from mixed dataset to repair"),
             "Figure 1. The task. No step may look at the clean originals."))
    a(figure(table(["Format", "Clean example", "Corrupted example"], [
        ["Date", "2063-10-06", "$063-10-06"], ["Time", "12:17:12", "12:1^:12"],
        ["ISBN", "0-2824-4994-2", "02%24-4$994-2"],
        ["URL", "https://amazon.com/user/profile", "h$tps://amazon.com/user/profile"]],
        numeric_from=9), "Illustrative clean and corrupted rows."))
    a("""<p><b>Relation to &beta;Max</b> (Luo, Wu, Kang, Fekete, Gopinath), whose data this project
uses: &beta;Max is given valid example strings and a validator that accepts or rejects, and reports repairing
86.9% of corrupted records, where a repair appears to mean the validator accepts it. This project gives the method neither, and counts a repair
only if it equals the original string. <b>The two numbers are not comparable, and no head-to-head
was run.</b></p>""")

    a("<h2>3. What is a Tsetlin Machine?</h2>")
    a("""<p>A Tsetlin Machine (Granmo, 2018) is a classifier built from propositional logic. The
input is a list of yes/no facts. The model is a set of <b>clauses</b>, each an AND of some facts or
their negations. A clause that is true casts a vote; the class with the most votes wins. Learning
adjusts which facts each clause contains using small finite-state automata that receive rewards and
penalties. There are no layers and no gradient descent.</p>""")
    a(figure(tm_diagram(), "Figure 2. Prediction by clause voting (illustrative clauses, not taken "
             "from a trained model)."))
    a("""<p>Here the TM plays <b>fill-in-the-blank</b>: hide one character and predict it from two
neighbours each side (and their types), its position from both ends and its place within a field. A
character the model finds very unlikely is a repair candidate. The main variant, the
<b>coalesced TM</b>, shares one pool of clauses across all characters, each clause carrying a weight
per character. Settings: 2,000 clauses, at most 32 literals per clause, 15 training passes
(60 in Phase 2c). Three other variants were tried: a probability layer on top, a convolutional TM and
a graph TM.</p>""")

    a("<h2>4. Tsetlin Machine versus a large language model</h2>")
    a(figure(llm_diagram(), "Figure 3. Where the knowledge comes from."))
    a(table(["", "Tsetlin Machine", "LLM"], [
        ["Learns from", "the dataset in front of it", "very large text corpora, in advance"],
        ["Model", "thousands of AND-rules and integer weights", "billions of continuous weights"],
        ["Prior knowledge of dates, URLs", "none", "extensive"],
        ["Training cost here", "about 134 s per small dataset on CPU", "none per dataset; inference cost instead"],
        ["Inspection", "each rule can be printed", "internal weights are not readable"],
        ["Typical failure here", "too unsure to make an edit", "expected: plausible but wrong value (not tested)"],
        ["Data handling", "stays local", "hosted models receive the records"]], numeric_from=9))
    a("""<p><b>How an LLM could be used in this project</b> (none of this has been run): (1) as a
repairer, given the whole mixed dataset in a prompt; (2) to propose a rule or grammar for the format,
which ordinary code then applies; (3) as a further comparator. A fair test needs care: an LLM already
knows common formats, so success would not show that it learned them from the data; novel or private
formats would be the informative case. No method can recover a random digit that was overwritten,
whatever its size.</p>""")

    a("<h2 class='new'>5. Data and evaluation protocol</h2>")
    a("""<p>Data come from the &beta;Max artifact: 100 valid strings per format (date, time, ISBN,
IPv4, IPv6, URL) with single, double and triple corruption. The paper describes them as manually collected (URL: 70 distinct strings). They are benchmark
strings, not realistic records: 50 of 100 IPv4 addresses have a part above 255 and only 5 of 100
ISBNs have a valid check digit. A test dataset holds 50 rows of one half of the originals, with 10%, 30% or 50% corrupted
in the later repair tests (30% in the guessing study and the calibration check). Phase 1 used all 100 rows per format.</p>""")
    a(figure(flow([("100 originals", ["per format"]), ("Frozen split", ["fold A / fold B"]),
                   ("Choose settings", ["on one fold"]), ("Score", ["on the other"]),
                   ("Swap, pool", ["paired bootstrap"])], "Two-fold cross-fitting"),
             "Figure 4. Two-fold cross-fitting. Settings are chosen on one fold and scored "
             "on the other; inside a dataset each row is scored by a model trained on the other "
             "four fifths of the rows."))
    a("""<ul><li><b>Pre-registration:</b> from Phase 2 on, gates, grids and pass/fail labels were committed before the
runs they judge; later changes are logged. Phase 2c's training length and formats were chosen after
seeing earlier results.</li>
<li><b>Metrics:</b> exact repair (main), damage (share of clean rows changed; limit 2% for a verdict, 1% when choosing settings),
log-loss in nats for guessing (lower is better), detection F1.</li>
<li><b>Hard mode:</b> the released corruption inserts symbols (<span class="mono">^ ! &amp; $ %</span>)
that never occur in clean date, time or ISBN rows, so on those formats "contains an odd symbol or has
an odd length" detects every bad row. A second corruption using only legitimate characters removes the
symbol cue; length changes remain.</li></ul>""")

    a("<h2>6. Results, phase by phase</h2>")
    a("<h3>6.1 Baselines (Phase 1): the bar</h3>")
    a(figure(bars([("Date", [0.59, 0.30, 0.17]), ("Time", [0.51, 0.32, 0.17]),
                   ("ISBN", [0.42, 0.14, 0.03])],
                  [("Shape template", BLUE), ("Masked logistic regression", ORANGE),
                   ("Character n-gram", GREY)], "Baseline exact repair", 0.7),
             "Figure 5. Exact repair, one change per row, 30% corrupted, mean of 5 seeds."))
    a("""<p>The template method learns the majority shape (such as <span class="mono">dddd-dd-dd</span>),
damages no clean row and detects every bad row (F1 1.00). The learned baselines damaged 21&ndash;99%
of clean rows under a fixed threshold.</p>""")

    a("<h3>6.2 First TM (Phase 2): a counting table in disguise</h3>")
    a("""<p>12,960 runs. Detection F1 1.00 on date and time; ISBN failed 6 of 9 level-by-rate cells (F1 0.70 at 10%
corrupted, 0.90 at 30%; 50% passed at 0.95). The model's only input was the character position, so its row flags matched a per-position
counter on <b>13,500 of 13,500</b> rows and 42 of 48 configurations gave identical output. Closed as
a negative result. Lesson: check what a model adds over counting before reading its rules.</p>""")

    a("<h3>6.3 Four TM variants (Phase 2b)</h3>")
    a(figure(diverging([("Coalesced TM (V1)", 0.083, 0.068, 0.096),
                        ("V1 + probability layer (V2)", 0.104, 0.084, 0.125),
                        ("Convolutional TM (V3)", 0.583, 0.550, 0.616),
                        ("Graph TM (V4, reduced scope)", 1.329, 1.292, 1.361)],
                       "TM log-loss minus logistic regression", -0.25, 1.55),
             "Figure 6. Log-loss of each variant minus logistic regression on the same inputs, "
             "with 95% intervals (date, time, ISBN, URL; 144 datasets; V4 seed 1 only)."))
    a(table(["Comparison for the best variant (V1)", "Log-loss difference [95% CI]"], [
        ["against position-only counter (all gain from URL)", "&minus;0.289 [&minus;0.310, &minus;0.269]"],
        ["against Witten-Bell back-off counter", "&minus;0.371 [&minus;0.402, &minus;0.340]"],
        ["against logistic regression", "+0.083 [+0.068, +0.096]"],
        ["against logistic regression, IPv4 + IPv6 confirmation", "&minus;0.002 [&minus;0.017, +0.012]"]]))
    a("""<p>Context carries almost nothing on the fixed-width formats (logistic regression against
position counting, not pre-registered: date &minus;0.09, time +0.03, ISBN +0.14 nats) and a great deal on URL
(about &minus;2.1). In this study's repair stage no method met the
damage limit and the one revision failed its sanity check, so its repair numbers are descriptive only. Cost per dataset: counters 0.1 s, logistic regression 0.7 s,
V1 134 s, V3 315 s, V4 407 s (shared GPU; the others CPU).</p>""")

    a("<h3>6.4 Two new formats (Phase 2c)</h3>")
    a(figure(bars([("JSON records", [0.645, 0.747]), ("Tiny C programs", [1.231, 1.156])], two,
                  "Log-loss on two new formats", 1.45, "{:.3f}"),
             "Figure 7. Log-loss (lower is better), TM trained 60 passes against logistic "
             "regression."))
    a("""<p>Differences: JSON &minus;0.102 [&minus;0.186, &minus;0.029], C +0.075 [+0.024, +0.125].
A pass needed a win on both formats and a loss on either was a fail: <b>fail</b>. The TM beat both counting methods on both
formats and was worse than logistic regression on digits on both.</p>""")

    a("<h3>6.5 Repair test (Phase 3)</h3>")
    a(figure(repair_diagram(), "Figure 8. The repair pipelines. Each was run with the TM, logistic "
             "regression and two counters as the character model."))
    a(figure(bars([("One change", [0.000, 0.173]), ("Two changes", [0.000, 0.037]),
                   ("Three changes", [0.000, 0.012])],
                  [("TM system", BLUE), ("Reference (chosen on tuning data, damage at most 1%)", ORANGE)],
                  "Phase 3 exact repair", 0.2, "{:.3f}"),
             "Figure 9. Exact repair on the test folds: original corruption, six formats, three rates and three seeds pooled. The TM system repaired "
             "0 of 4,860 corrupted rows."))
    a(table(["System (all levels pooled)", "Exact repair", "Clean rows damaged", "Detection F1"], [
        ["TM system (A+T)", "0.000", "0.000", "0.028"],
        ["Reference: back-off counter, A+T", "0.089", "0.008", "0.794"],
        ["Plain template (shape or variable-width; damage is from URL)", "0.223", "0.105", "0.878"],
        ["Plain template, fixed-width formats only", "0.300", "0.006", "0.985"]]))
    a(figure(bars([(f, [r, c]) for f, r, c in (
        ("Date", 0.064, 0.457), ("Time", 0.069, 0.326), ("ISBN", 0.091, 0.291),
        ("IPv4", 0.073, 0.214), ("IPv6", 0.005, 0.144), ("URL", 0.232, 0.221))],
        [("Reference system", ORANGE), ("Template taught on clean rows", GREY)],
        "Reference against clean-template ceiling", 0.55, "{:.3f}"),
        "Figure 10. Per format, test folds, all levels pooled (not powered). Even a template taught on clean rows, an oracle for "
        "that method, repairs under half."))
    a("""<p>Verdict under the pre-registered rule: <b>Fail (inferior)</b>. In hard mode the TM also
repaired nothing, against a reference of 0.029 / 0.010 / 0.000 (too low to be informative).</p>""")

    a("<h3>6.6 Are the TM's rules readable?</h3>")
    a(figure(bars([("URL", [92]), ("Date", [76]), ("Time", [67]), ("IPv4", [65]), ("ISBN", [57]),
                   ("IPv6", [49])], [("Agreement", BLUE)], "Agreement of the 128 heaviest rules",
                  130, "{:.0f}%"),
             "Figure 11. How often the 128 heaviest rules per character make the same choice as the "
             "full model. The bar set for the study was 95%."))
    a("""<p>About 1,900 of 2,000 clauses are non-empty; 84&ndash;95% of literals are negations;
typical clause length is 2 (date, time, ISBN) to 19 (IPv6). No format reached the bar. This is one
model and one way of selecting rules.</p>""")

    a("<h3>6.7 Calibration follow-up</h3>")
    a(figure(bars([("Unchanged", [0.000, 0.000]), ("Plain temperature", [0.084, 0.045]),
                   ("Robust temperature", [0.103, 0.071]), ("Fixed, 4x sharper*", [0.183, 0.176])],
                  [("Dev half A (needed 0.094)", BLUE), ("Dev half B (needed 0.125)", ORANGE)],
                  "Calibrated TM exact repair", 0.22, "{:.3f}"),
             "Figure 12. TM exact repair on a small tuning subset (one change per row, 30% "
             "corrupted). *Diagnostic only: the sharpening was fixed by hand, not found without labels, so it could not count for the gate."))
    a("""<p>Both halves had to pass, so the test stopped: <b>fail at the first gate</b>. Lending the
TM logistic regression's damage model, with its probabilities unchanged, gave 0.007 / 0.011. The same
fixed sharpening also raised logistic regression (to 0.278 / 0.247 at 2x and 0.234 / 0.240 at 4x), which
stayed above the TM in each setting.</p>""")

    a("<h2>7. Why these results? Evidence and interpretation</h2>")
    a(figure(bars([("TM", [4.5, 1.6]), ("Logistic regression", [7.3, 1.5]),
                   ("Back-off counter", [9.3, 1.9])],
                  [("On damaged characters", BLUE), ("On clean characters", GREY)],
                  "Surprisal by model", 11, "{:.1f}"),
             "Figure 13. Mean surprise (nats) at damaged and clean characters; examined after the "
             "Phase 3 verdict on 180 corrupted rows (original corruption, one change, 30%, seed 1)."))
    a(table(["Cause", "Evidence", "How sure"], [
        ["The benchmark's digits are close to random, so little beyond position can be learned on date, time, ISBN",
         "context gain near zero; large on URL", "Gain measured (not pre-registered); cause is interpretation"],
        ["The released corruption makes detection trivial, so detection says little about format learning",
         "the rule 'odd symbol or odd length' reaches F1 1.00 on date, time, ISBN", "Measured"],
        ["The TM is too unsure about odd characters, so an edit rarely pays",
         "surprise 4.5 vs 7.3 and 9.3 nats; sharpening raises repair from 0", "Supported, only partly tested"],
        ["The TM is worse at finding the wrong character",
         "damaged position in top three 84&ndash;90% vs 95&ndash;97%", "Measured; effect on repair not isolated"],
        ["The damage learner is not the main problem", "borrowed model gives 0.007 / 0.011",
         "Tested on a small subset"],
        ["Exact repair is limited for every method: an overwritten random digit cannot be recovered",
         "oracle template 14&ndash;46% per format", "Interpretation"],
        [("Why the TM trails logistic regression: little training data per model (about 40 rows), and votes "
         "that are not trained to be probabilities"), "none directly", "Speculation, untested"]],
        numeric_from=9))

    a("<h2>8. Limitations</h2>")
    a("""<ul><li>Benchmark strings, not realistic records; nothing here speaks to real data.</li>
<li>Limited TM budgets and settings; one TM seed in the repair tests. This does not show that
Tsetlin Machines cannot do the task.</li>
<li>All six main formats have now been seen, so further work on them is exploratory.</li>
<li>No LLM and no &beta;Max head-to-head was run.</li>
<li>Conflicting goals in the project notes: "match the baselines" versus "beat counting". Both
readings were reported where it mattered; neither is met for repair.</li></ul>""")

    a("<h2>9. Proposed next steps, and questions for you</h2>")
    a("""<ol><li><b>Is a careful negative result enough?</b> My proposal: stop experiments on these
formats and write it up.</li>
<li><b>Which goal counts:</b> match the simple methods, or beat them?</li>
<li><b>Would an LLM comparison add value,</b> given that it knows common formats already?</li>
<li><b>Is there real or private-format data</b> where context carries more information than random
digits? That is the most promising place to test again.</li>
<li><b>Should &beta;Max be run head-to-head</b> under its own assumptions (examples and a validator)?</li></ol>""")

    a("<h2>Appendix: how the work was done</h2>")
    a("""<p><b>Use of AI tools.</b> Code, experiment runs, analysis and drafting were done with an AI
coding assistant under my direction; review passes were done by separate AI agents, not by human
reviewers.</p>""")
    a(table(["Where", "What"], [
        ["ROADMAP.md, docs/DECISIONS.md", "plan and the log of 62 decisions"],
        ["docs/*_STUDY.md, docs/*_RESULTS.md", "rules fixed in advance, and outcomes"],
        ["src/datarepair/, scripts/, tests/", "harness, models, runners, reports, tests"],
        ["results/ (not in git)", "raw outputs; checksums are recorded in the docs"]], numeric_from=9))
    a("""<p class="meta">Software: Python 3.12, tmu 0.8.3, scikit-learn, Graph TM library on GPU.
References: O. C. Granmo, <i>The Tsetlin Machine</i>, arXiv:1804.01508, 2018. Z. Luo, X. Wu,
H. J. Kang, A. Fekete, R. Gopinath, <i>Maximal Format-Free Data Repair</i>, 2026.</p>""")

    return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            "<title>DataRepairTM report</title><style>" + CSS + "</style></head><body>"
            + "\n".join(s) + "</body></html>")


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8", newline="\n")
    print(OUT)
