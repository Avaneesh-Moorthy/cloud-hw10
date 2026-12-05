#!/bin/bash
# HW10 listener VM startup script (Ubuntu 24.04). Installs once, then systemd starts the
# forbidden-country listener on every boot. Its stdout is in: journalctl -u hw10-listener
set -euo pipefail
LOCK=/var/lib/hw10_installed
md() { curl -sf -H "Metadata-Flavor: Google" \
       "http://metadata.google.internal/computeMetadata/v1/instance/attributes/$1"; }
if [ -f "$LOCK" ]; then echo "hw10: already installed, systemd starts hw10-listener"; exit 0; fi

PROJECT=$(curl -sf -H "Metadata-Flavor: Google" http://metadata.google.internal/computeMetadata/v1/project/project-id)
REPO=$(md repo); SUB=$(md subscription); BUCKET=$(md bucket)

apt-get update -y
apt-get install -y python3-venv git
id hw10 >/dev/null 2>&1 || useradd --system --home-dir /opt/hw10 --shell /usr/sbin/nologin hw10
mkdir -p /opt/hw10
rm -rf /opt/hw10/repo && git clone --depth 1 "$REPO" /opt/hw10/repo
python3 -m venv /opt/hw10/venv
/opt/hw10/venv/bin/pip install -q -r /opt/hw10/repo/hw10/app/requirements-listener.txt
chown -R hw10:hw10 /opt/hw10

cat > /etc/systemd/system/hw10-listener.service <<UNIT
[Unit]
Description=HW10 forbidden-country listener (Pub/Sub)
After=network-online.target
Wants=network-online.target

[Service]
User=hw10
ExecStart=/opt/hw10/venv/bin/python -u /opt/hw10/repo/hw10/app/forbidden_listener.py --project $PROJECT --subscription $SUB --bucket $BUCKET --log-object forbidden_logs/hw10_forbidden_requests.log
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now hw10-listener
touch "$LOCK"
