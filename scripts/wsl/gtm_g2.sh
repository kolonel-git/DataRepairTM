source "$(dirname "$0")/gtm_env.sh"
cd /mnt/c/dev/research/academic/DataRepairTM
PYTHONPATH=src python -W ignore scripts/variant_run.py g2 --repair v2 --scorers x --configs "$@" --seeds 1 --procs 3 --out results/variants/g2v2_gtm.jsonl > results/variants/g2v2_gtm.log 2> /tmp/gtm_g2.err
tail -1 results/variants/g2v2_gtm.log; grep -v "PyCUDA\|failed: an\|^Init\|^Prep\|^Enc" /tmp/gtm_g2.err | tail -5
