#!/bin/bash
# HW10 show_db.sh - both tables (every application request + non-200 requests).
# Runs dbq.py ON a running web-server VM (its service account may reach Cloud SQL and the secret).
source "$(dirname "$0")/common.sh"
CONN=$(tfout sql_connection_name)
VM=$(gc compute instances list --filter="name~^hw10-web- AND status=RUNNING" --format='value(name)' | head -1)
echo "==> Cloud SQL $CONN, database hw10 (queried from $VM)"
vm_ssh "$VM" "cd /opt/hw10/repo/hw10/app && sudo -u hw10 /opt/hw10/venv/bin/python dbq.py --sql-instance $CONN --tables ${*:-}" \
  | tee ~/hw10_db_$(date +%H%M%S).txt
