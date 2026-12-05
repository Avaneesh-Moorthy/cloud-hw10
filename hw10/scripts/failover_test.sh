#!/bin/bash
# HW10 failover_test.sh - stop one web-server VM while requests keep going (HW8 method).
#   bash failover_test.sh       options: STOP_VM=hw10-web-a BASELINE=30 DOWN=90 AFTER=90 RESTART=1
# t=0         lb_client.py: 1 request/s to the LB (prints X-Instance), + health-state logger
# t=BASELINE  gcloud compute instances stop  STOP_VM
# +DOWN       gcloud compute instances start STOP_VM   (RESTART=1; recovery is optional)
# +AFTER      stop the client, analyse, pack ~/hw10_results.tgz
set -uo pipefail
source "$(dirname "$0")/common.sh"
STOP_VM=${STOP_VM:-hw10-web-a}; Z=$(zone_of "$STOP_VM")
BASELINE=${BASELINE:-30}; DOWN=${DOWN:-90}; AFTER=${AFTER:-90}; RESTART=${RESTART:-1}
LB=$(tfout lb_ip); OUT=~/hw10_results; rm -rf "$OUT"; mkdir -p "$OUT"
echo "==> LB $LB; will stop $STOP_VM ($Z) after ${BASELINE}s"
python3 "$HERE/health.py" --watch > "$OUT/health.log" 2>&1 & HP=$!
python3 "$HERE/lb_client.py" -d "$LB" --csv "$OUT/client.csv" > "$OUT/client.log" 2>&1 & CP=$!
sleep 1; tail -n +1 -f "$OUT/client.log" & TP=$!

sleep "$BASELINE"
echo "######## STOPPING VM $STOP_VM"
T0=$(date +%s.%N)
( gc compute instances stop "$STOP_VM" --zone="$Z" --quiet >"$OUT/stop.log" 2>&1
  echo "KILL $T0 $(date +%s.%N)" >> "$OUT/events.txt"; echo "######## $STOP_VM is TERMINATED" ) & SP=$!
sleep "$DOWN"; wait $SP
if [ "$RESTART" = 1 ]; then
  echo "######## STARTING VM $STOP_VM"
  T1=$(date +%s.%N)
  gc compute instances start "$STOP_VM" --zone="$Z" --quiet >"$OUT/start.log" 2>&1
  echo "START $T1 $(date +%s.%N)" >> "$OUT/events.txt"; echo "######## $STOP_VM is RUNNING"
  sleep "$AFTER"
fi
kill -INT $CP; wait $CP; sleep 1; kill $TP $HP 2>/dev/null
echo "$STOP_VM $Z" > "$OUT/killed_vm.txt"
echo; echo "================ ANALYSIS ================"
python3 "$HERE/analyze.py" "$OUT" | tee "$OUT/summary.txt"
tar czf ~/hw10_results.tgz -C ~ hw10_results && echo "Packed: ~/hw10_results.tgz"
