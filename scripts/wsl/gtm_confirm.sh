source "$(dirname "$0")/gtm_env.sh"
cd /mnt/c/dev/research/academic/DataRepairTM
T=$(grep "^gtm g2:" results/variants/select.log | tail -1 | sed 's/^gtm g2: //')
C=$(for t in $T; do echo $t | cut -d= -f2; done | sort -u)
PYTHONPATH=src python -W ignore scripts/variant_run.py g1 --scorers gtm --configs $C --formats ipv4 ipv6 --seeds 1 --procs 6 --out results/variants/g1_gtm_confirm.jsonl > results/variants/confirm_gtm.log 2>/tmp/gtm_c.err
PYTHONPATH=src python -W ignore scripts/variant_run.py g2 --repair v2 --scorers x --configs $T --formats ipv4 ipv6 --seeds 1 --procs 6 --out results/variants/g2v2_gtm_confirm.jsonl >> results/variants/confirm_gtm.log 2>>/tmp/gtm_c.err
tail -2 results/variants/confirm_gtm.log
