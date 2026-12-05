#!/bin/bash
# HW10 cleanup.sh - terraform destroy (ONLY what Terraform created for HW10), then prove it.
# Kept: the HW2 bucket (only HW10's IAM binding on it is removed), earlier homework resources,
# the project's APIs. Any reused/earlier Cloud SQL instance that is running is stopped.
set -uo pipefail
source "$(dirname "$0")/common.sh"
echo "==> terraform destroy"
terraform -chdir="$TF_DIR" destroy -auto-approve -input=false
echo; echo "==> earlier Cloud SQL instances: make sure none is left running"
for I in $(gc sql instances list --format='value(name)'); do
  ST=$(gc sql instances describe "$I" --format='value(settings.activationPolicy)')
  if [ "$ST" = ALWAYS ]; then echo "  stopping $I"; gc sql instances patch "$I" --activation-policy=NEVER --quiet; else echo "  $I: already stopped ($ST)"; fi
done
echo; bash "$HERE/status.sh"
echo; echo "==> terraform state (should be empty):"; terraform -chdir="$TF_DIR" state list || true
