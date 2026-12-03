# Shared crontab helpers for the scripts/install_*_cron.sh installers (2026-12-03 code cleanup, owner decision).
# Each installer owns one block between its BEGIN and END marker lines; everything else in the crontab is kept.
# Sourced (not run); the installer's `set -euo pipefail` applies.

# The current crontab without this block and without blank lines (an empty crontab counts as empty).
cron_block_kept() {   # BEGIN END
  local current
  current="$(crontab -l 2>/dev/null || true)"
  printf '%s\n' "$current" | awk -v b="$1" -v e="$2" '$0 == b {skip = 1} !skip && NF {print} $0 == e {skip = 0}'
}

# Remove the block.
cron_block_remove() {   # BEGIN END
  local kept
  kept="$(cron_block_kept "$1" "$2")"
  printf '%s\n' "$kept" | crontab -
}

# Put the block (BEGIN line, entries, END line) at the end of the crontab, replacing an older copy of it.
cron_block_install() {   # BEGIN END BLOCK
  local kept
  kept="$(cron_block_kept "$1" "$2")"
  { [ -n "$kept" ] && printf '%s\n' "$kept"; printf '%s\n' "$3"; } | crontab -
}

# Print the installed block.
cron_block_show() {   # BEGIN END
  crontab -l | awk -v b="$1" -v e="$2" '$0 == b {show = 1} show {print} $0 == e {show = 0}'
}

# The host time zone name (the entries are written in Taipei time).
cron_host_tz() {
  timedatectl show -p Timezone --value 2>/dev/null || cat /etc/timezone 2>/dev/null || echo unknown
}
