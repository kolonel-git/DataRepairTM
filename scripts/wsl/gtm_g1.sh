source "$(dirname "$0")/gtm_env.sh"
cd /mnt/c/dev/research/academic/DataRepairTM
PYTHONPATH=src python -W ignore scripts/variant_run.py g1 --scorers gtm --configs clauses500_depth1_seed1 clauses500_depth2_seed1 --seeds 1 --procs 3 --out results/variants/g1_gtm.jsonl > results/variants/g1_gtm.log 2> /tmp/gtm_g1.err
tail -2 results/variants/g1_gtm.log; grep -v "PyCUDA\|failed: an\|^Init\|^Prep\|^Enc" /tmp/gtm_g1.err | tail -5
