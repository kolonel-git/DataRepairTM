#!/usr/bin/env bash
# Stage-2 chain for the variant study: wait for each stage-1 grid, select on dev, run repair.
set -u
cd "$(dirname "$0")/.."
PY=".venv/Scripts/python.exe -W ignore"
export PYTHONPATH=src
R=results/variants
until grep -q "1152/1152" $R/g1_cotm.log 2>/dev/null; do sleep 60; done
T=$($PY scripts/variant_select.py $R/g1_cotm.jsonl -- cotm cotm_helin 2>>$R/select.log)
echo "cotm g2: $T" >> $R/select.log
$PY scripts/variant_run.py g2 --repair v2 --scorers x --configs $T --procs 8 --out $R/g2v2_cotm.jsonl > $R/g2v2_cotm.log 2>&1
until grep -q "576/576" $R/g1_ctm.log 2>/dev/null; do sleep 60; done
T=$($PY scripts/variant_select.py $R/g1_ctm.jsonl -- ctm 2>>$R/select.log)
echo "ctm g2: $T" >> $R/select.log
$PY scripts/variant_run.py g2 --repair v2 --scorers x --configs $T --procs 20 --out $R/g2v2_ctm.jsonl > $R/g2v2_ctm.log 2>&1
echo chain-done >> $R/select.log
