#!/usr/bin/env bash
# Wrapper to install top-priority global ai-org rules into Claude Code, Codex CLI, and Antigravity.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 -B "$SCRIPT_DIR/install_global_rules.py" "$@"
