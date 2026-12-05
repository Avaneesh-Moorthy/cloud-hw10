#!/bin/bash
# HW10 run_client.sh - run the PROVIDED http-client on VM hw10-listener (not a web server)
#   bash run_client.sh [N=15] [path to the Linux http-client, default ~/http-client]
set -euo pipefail
source "$(dirname "$0")/common.sh"
N=${1:-15}; BIN=${2:-$HOME/http-client}
LB=$(tfout lb_ip); Z=$(zone_of hw10-listener)
echo "==> copying $BIN to hw10-listener"
gc compute scp "$BIN" hw10-listener:~/http-client --zone="$Z" --quiet
echo "==> $N requests from hw10-listener to the load balancer http://$LB/"
vm_ssh hw10-listener "chmod +x ~/http-client; echo client VM: \$(hostname);
  ./http-client -d $LB -p 80 -b none -w pages -n $N -i 11999 -v > client_out.txt 2>&1;
  echo; echo 'Responses (status line + backend):';
  awk '/^Requesting/{f=\$2} /^[0-9][0-9][0-9] /{s=\$0} /^X-Instance/{print \"  \" f \"  ->  \" s \"   \" \$0}' client_out.txt;
  echo; echo 'Status codes:'; grep -E '^[0-9]{3} ' client_out.txt | sort | uniq -c;
  echo 'Backends:'; grep '^X-Instance' client_out.txt | sort | uniq -c"
