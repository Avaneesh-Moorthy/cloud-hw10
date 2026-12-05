#!/bin/bash
# HW10 show_logs.sh - Cloud Logging entries of the web servers + output of the Pub/Sub listener
source "$(dirname "$0")/common.sh"
F="logName=\"projects/$PROJECT_ID/logs/hw10-web-server\""
echo "==> schema initialisation (both servers started together; named lock -> one creates, one waits)"
gc logging read "$F AND jsonPayload.who:*" --freshness=1d --limit=10 \
  --format="table(timestamp.date('%H:%M:%S'):label=TIME, jsonPayload.who:label=SERVER, jsonPayload.lock_wait_s:label=LOCK_WAIT_S, jsonPayload.created.list():label=CREATED, jsonPayload.already_present.list():label=ALREADY_PRESENT)"
echo; echo "==> Cloud Logging, severity >= WARNING (404 WARNING, 501 ERROR, 400 CRITICAL)"
gc logging read "$F AND severity>=WARNING" --freshness=1d --limit=${LIMIT:-40} \
  --format="table(timestamp.date('%H:%M:%S'):label=TIME, severity, jsonPayload.status:label=STATUS, jsonPayload.method:label=METHOD, jsonPayload.path:label=PATH, jsonPayload.country:label=COUNTRY, jsonPayload.served_by:label=SERVED_BY)"
echo; echo "==> counts by severity (last day)"
for S in WARNING ERROR CRITICAL; do
  printf "  %-9s %s\n" $S "$(gc logging read "$F AND severity=$S" --freshness=1d --limit=2000 --format='value(timestamp)' | wc -l)"
done
echo; echo "==> forbidden-country listener on hw10-listener (its standard output)"
vm_ssh hw10-listener "sudo journalctl -u hw10-listener --no-pager -o cat -n ${N:-25}"
