# common.sh - shared settings for the HW10 scripts (sourced, not run)
PROJECT_ID=${PROJECT_ID:-cedar-pottery-508921-u1}
REGION=${REGION:-us-central1}
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TF_DIR="$HERE/../terraform"
export PROJECT_ID REGION BACKEND_SERVICE=hw10-bs
export PATH="$HOME/bin:$PATH"   # Terraform installed by install_terraform.sh
tfout() { terraform -chdir="$TF_DIR" output -raw "$1"; }
gc() { gcloud --project="$PROJECT_ID" "$@"; }
zone_of() { gc compute instances list --filter="name=$1" --format='value(zone.basename())'; }
vm_ssh() { local vm=$1; shift; gc compute ssh "$vm" --zone="$(zone_of "$vm")" --quiet --command "$*"; }
hr() { echo; echo "------------------------------------------------------------ $*"; }
