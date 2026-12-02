#!/usr/bin/env bash
# Maintenance account is required for the agreed expiry deletions.
set -uo pipefail
cd "$(dirname "$0")/.."
status=0
printf '%s Reference retention started\n' "$(date -Is)"
scripts/manage_as_owner.sh purge_reference_documents --apply || status=1
scripts/manage_as_owner.sh purge_reference_staging --apply || status=1
printf '%s Reference retention finished: status=%s\n' "$(date -Is)" "$status"
exit "$status"
