#!/usr/bin/env bash
# Jalankan sekali dari terminal Uncle (tanpa sudo). Aman diulang.
set -e; D=$(dirname "$0")
mkdir -p ~/.claude/agents && cp "$D"/agents/*.md ~/.claude/agents/
echo "Agen terpasang di ~/.claude/agents: $(ls "$D"/agents | tr '\n' ' ')"
# Proyek purchasing (opsional): hanya bila repo-nya ada di server ini.
if [ -d ~/purchase-alurbarang ]; then
  cp "$D"/purchasing/CLAUDE.md ~/purchase-alurbarang/CLAUDE.md
  cp "$D"/purchasing/deploy.sh ~/purchase-alurbarang/deploy.sh
  echo "CLAUDE.md dan deploy.sh purchasing terpasang. Agar deploy jalan tanpa sudo: sudo usermod -aG docker $USER (lalu login ulang)."
fi
