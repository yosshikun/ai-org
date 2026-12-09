#!/usr/bin/env bash
# Common setup script for Antigravity, OpenAI Codex (CLI/Cloud), Claude Code, and local machines.
set -euo pipefail

export PYTHONDONTWRITEBYTECODE=1

SKIP_DOCKER_PULL=0
RUN_TESTS=0
for arg in "$@"; do
  case "$arg" in
    --skip-docker-pull) SKIP_DOCKER_PULL=1 ;;
    --run-tests) RUN_TESTS=1 ;;
    -h|--help)
      echo "Usage: bash scripts/setup_env.sh [--skip-docker-pull] [--run-tests]"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

REPO_ROOT="$(git rev-parse --show-toplevel)"
PINNED_IMAGE="python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 (3.10+) is required." >&2
  exit 1
fi

if [ "$SKIP_DOCKER_PULL" -eq 0 ]; then
  if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    if ! docker image inspect "$PINNED_IMAGE" >/dev/null 2>&1; then
      echo "Pulling pinned sandbox image ($PINNED_IMAGE)..."
      if ! docker pull -q "$PINNED_IMAGE"; then
        echo "WARNING: docker pull failed (offline or registry restricted). Local --sandbox docker checks will require network once." >&2
      fi
    fi
  else
    echo "NOTE: Docker daemon not available; skipping sandbox image pull." >&2
  fi
fi

python3 -B "$REPO_ROOT/scripts/check_gate.py" --check-env

if [ "$RUN_TESTS" -eq 1 ]; then
  echo ""
  echo "== Running governance/test_gate.py =="
  (cd "$REPO_ROOT" && python3 -B -m unittest governance/test_gate.py -v)
fi
