#!/bin/bash
# HW10 web-server VM startup script (Terraform passes it as metadata "startup-script").
# Runs as root at every boot. The installation runs once (lock file); after that systemd
# starts the web server by itself on every boot (e.g. after the failover test restarts the VM).
set -euo pipefail
LOCK=/var/lib/hw10_installed
md() { curl -sf -H "Metadata-Flavor: Google" \
       "http://metadata.google.internal/computeMetadata/v1/instance/attributes/$1"; }
if [ -f "$LOCK" ]; then echo "hw10: already installed, systemd starts hw10-web"; exit 0; fi

PROJECT=$(curl -sf -H "Metadata-Flavor: Google" http://metadata.google.internal/computeMetadata/v1/project/project-id)
REPO=$(md repo); BUCKET=$(md bucket); PREFIX=$(md prefix); TOPIC=$(md topic)
SQL=$(md sql-instance); DB_NAME=$(md db-name); DB_USER=$(md db-user); DB_SECRET=$(md db-secret)

apt-get update -y
apt-get install -y python3-venv git
id hw10 >/dev/null 2>&1 || useradd --system --home-dir /opt/hw10 --shell /usr/sbin/nologin hw10
mkdir -p /opt/hw10
rm -rf /opt/hw10/repo && git clone --depth 1 "$REPO" /opt/hw10/repo
python3 -m venv /opt/hw10/venv
/opt/hw10/venv/bin/pip install -q -r /opt/hw10/repo/hw10/app/requirements-web.txt
chown -R hw10:hw10 /opt/hw10

cat > /etc/systemd/system/hw10-web.service <<UNIT
[Unit]
Description=HW10 file web server (Cloud SQL logging, behind the Network LB)
After=network-online.target
Wants=network-online.target

[Service]
User=hw10
WorkingDirectory=/opt/hw10/repo/hw10/app
AmbientCapabilities=CAP_NET_BIND_SERVICE
ExecStart=/opt/hw10/venv/bin/python -u web_server.py --port 80 --project $PROJECT --bucket $BUCKET --prefix $PREFIX --topic $TOPIC --sql-instance $SQL --db-name $DB_NAME --db-user $DB_USER --db-secret $DB_SECRET
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now hw10-web
touch "$LOCK"
