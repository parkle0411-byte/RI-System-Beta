#!/usr/bin/env bash
# Candidate installer: run only during the approved deployment.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
BEGIN='# >>> ri-system reference retention (managed)'
END='# <<< ri-system reference retention'
current="$(crontab -l 2>/dev/null || true)"
kept="$(printf '%s\n' "$current" | awk -v b="$BEGIN" -v e="$END" '$0 == b {skip = 1} !skip && NF {print} $0 == e {skip = 0}')"
if [ "${1:-}" = '--remove' ]; then
  printf '%s\n' "$kept" | crontab -
  echo 'Reference retention cron removed.'
  exit 0
fi
tz="$(timedatectl show -p Timezone --value 2>/dev/null || cat /etc/timezone 2>/dev/null || echo unknown)"
[ "$tz" = 'Asia/Taipei' ] || { echo "Host time zone is $tz, expected Asia/Taipei." >&2; exit 1; }
mkdir -p "$ROOT/logs"
block="$BEGIN
20 5 * * * cd \"$ROOT\" && bash scripts/run_reference_retention.sh >> logs/reference-retention.log 2>&1
$END"
{ [ -n "$kept" ] && printf '%s\n' "$kept"; printf '%s\n' "$block"; } | crontab -
echo 'Reference retention cron installed.'
