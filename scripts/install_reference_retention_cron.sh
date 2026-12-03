#!/usr/bin/env bash
# Candidate installer: run only during the approved deployment.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
BEGIN='# >>> ri-system reference retention (managed)'
END='# <<< ri-system reference retention'
. "$ROOT/scripts/lib/cron_block.sh"   # 2026-12-03: shared crontab block helpers
if [ "${1:-}" = '--remove' ]; then
  cron_block_remove "$BEGIN" "$END"
  echo 'Reference retention cron removed.'
  exit 0
fi
tz="$(cron_host_tz)"
[ "$tz" = 'Asia/Taipei' ] || { echo "Host time zone is $tz, expected Asia/Taipei." >&2; exit 1; }
mkdir -p "$ROOT/logs"
block="$BEGIN
20 5 * * * cd \"$ROOT\" && bash scripts/run_reference_retention.sh >> logs/reference-retention.log 2>&1
$END"
cron_block_install "$BEGIN" "$END" "$block"
echo 'Reference retention cron installed.'
