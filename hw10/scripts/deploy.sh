#!/bin/bash
# HW10 deploy.sh - create everything with Terraform, then wait until BOTH backends are healthy.
#   cd hw10/scripts && bash deploy.sh          (Cloud Shell; installs Terraform to ~/bin if it is missing)
set -euo pipefail
source "$(dirname "$0")/common.sh"
gcloud config set project "$PROJECT_ID" >/dev/null 2>&1

echo "==> Terraform"
terraform version 2>/dev/null | grep -q '^Terraform v' || bash "$HERE/install_terraform.sh"
terraform version | head -1
echo "==> terraform init";      terraform -chdir="$TF_DIR" init -input=false
echo "==> terraform validate";  terraform -chdir="$TF_DIR" validate
echo "==> terraform plan";      terraform -chdir="$TF_DIR" plan -input=false -out=hw10.tfplan > /tmp/hw10_plan.txt
tail -n 25 /tmp/hw10_plan.txt
echo "==> terraform apply (Cloud SQL takes ~10 min, then the VMs)"
terraform -chdir="$TF_DIR" apply -input=false hw10.tfplan
terraform -chdir="$TF_DIR" output

echo; echo "==> waiting until both backends are HEALTHY (VMs install Python packages, then connect to Cloud SQL)"
for i in $(seq 1 90); do
  L=$(python3 "$HERE/health.py"); echo "  $L"
  [ "$(grep -o '=HEALTHY' <<<"$L" | wc -l)" -ge 2 ] && break
  sleep 10
done

LB=$(tfout lb_ip)
echo; echo "==> 8 requests through the load balancer http://$LB/ (X-Instance = backend that answered)"
for i in $(seq 1 8); do
  curl -s -o /dev/null -D - "http://$LB/pages/$i.html" | tr -d '\r' \
    | awk '/^HTTP/{s=$0} /^X-Instance/{n=$2} /^X-Zone/{z=$2} END{print "  " s "   X-Instance: " n "   X-Zone: " z}'
done
echo; echo "Load balancer: http://$LB/"
