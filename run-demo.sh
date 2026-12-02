#!/bin/sh
set -eu
TASK_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
export MERSAD_DEMO_MODE=1
export MERSAD_SERIAL_DISABLED=1
export MERSAD_HOST="${MERSAD_HOST:-127.0.0.1}"
export MERSAD_PORT="${MERSAD_PORT:-8767}"
exec "$TASK_ROOT/run.sh" "$@"
