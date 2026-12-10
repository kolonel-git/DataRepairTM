"""Phase 2 Tsetlin Machine detector (docs/TM_DESIGN.md, DECISIONS D-040, D-041).

Needs the `tm` extra (tmu, numpy<2). Modules: `encode` (positional examples), `model` (TMU
wrapper with a fixed class list and clause tables), `detect` (out-of-fold denoising rounds and
row flags), `rules` (reduced clause sets, faithfulness, readable rendering).
"""
