#!/usr/bin/env bash
# 安裝每天的提醒排程到目前使用者的 crontab（需要在 docker 群組）。可重複執行：只會替換本腳本管理的那一段。
#   Signed Slip 提醒  每天台北 09:00（Alpha：0 1 * * * UTC）
#   付款提醒          每天台北 09:30（Alpha：30 1 * * * UTC）
# 主機時區必須是 Asia/Taipei（腳本會檢查）。輸出（JSON 結果）附加到 logs/reminders.log（不進版控）。
#
#   scripts/install_reminder_cron.sh            安裝或更新
#   scripts/install_reminder_cron.sh --remove   移除
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
BEGIN="# >>> ri-system reminders (managed by install_reminder_cron.sh)"
END="# <<< ri-system reminders"

. "$ROOT/scripts/lib/cron_block.sh"   # 2026-12-03: shared crontab block helpers

if [ "${1:-}" = "--remove" ]; then
  cron_block_remove "$BEGIN" "$END"
  echo "reminder cron entries removed"
  exit 0
fi

tz="$(cron_host_tz)"
[ "$tz" = "Asia/Taipei" ] || { echo "host time zone is $tz, expected Asia/Taipei" >&2; exit 1; }
mkdir -p "$ROOT/logs"

block="$BEGIN
0 9 * * * cd $ROOT && echo \"\$(date -Is) signed-slip \$(docker exec ri-backend python manage.py run_signed_slip_reminders 2>&1)\" >> logs/reminders.log
30 9 * * * cd $ROOT && echo \"\$(date -Is) payment \$(docker exec ri-backend python manage.py run_payment_reminders 2>&1)\" >> logs/reminders.log
$END"

cron_block_install "$BEGIN" "$END" "$block"
echo "reminder cron entries installed:"
cron_block_show "$BEGIN" "$END"
