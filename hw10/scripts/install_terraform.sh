#!/bin/bash
# HW10 install_terraform.sh - put a pinned Terraform binary in ~/bin (Cloud Shell's home
# directory persists between sessions; Cloud Shell no longer ships Terraform).
set -euo pipefail
VER=${TF_VERSION:-1.9.8}
if "$HOME/bin/terraform" version 2>/dev/null | grep -q "^Terraform v$VER"; then
  echo "Terraform $VER already in ~/bin"; exit 0
fi
mkdir -p "$HOME/bin"
TMP=$(mktemp -d)
curl -fsSL -o "$TMP/tf.zip" "https://releases.hashicorp.com/terraform/${VER}/terraform_${VER}_linux_amd64.zip"
unzip -o -q "$TMP/tf.zip" terraform -d "$HOME/bin"
rm -rf "$TMP"
"$HOME/bin/terraform" version | head -1
