#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SITE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
VAULT_ROOT="$(cd "$SITE_DIR/.." && pwd)"

cd "$VAULT_ROOT"
python3 site/scripts/sync_public_notes.py
python3 site/scripts/check_no_private_leaks.py

cd "$SITE_DIR"
npm ci
npx quartz build
