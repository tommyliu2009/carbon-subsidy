#!/usr/bin/env bash
# 減碳補助王每日更新包裝：寫 log，失敗寫 alerts/pending.txt。
# cron：35 5 * * *（台北時間），須在 07:50 前結束。
export TZ=Asia/Taipei PYTHONDONTWRITEBYTECODE=1 HOME="${HOME:-/home/box}" LANG=C.UTF-8
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
export ENABLE_PUSH=1
LOGDIR=/workspace/reports/cron
mkdir -p "$LOGDIR"
LOG="$LOGDIR/carbon_$(date +%Y%m%d).log"
{
  echo "======== $(date '+%Y-%m-%d %H:%M:%S %Z') 減碳補助王每日更新開始 ========"
  /workspace/carbon-subsidy/update.sh
  rc=$?
  echo "======== $(date '+%Y-%m-%d %H:%M:%S %Z') 結束（結束碼 $rc） ========"
  exit $rc
} >>"$LOG" 2>&1
rc=$?
if [ "$rc" -ne 0 ]; then
  now="$(date '+%Y-%m-%d %H:%M:%S')"
  echo "$now|carbon|減碳補助王更新失敗（結束碼 $rc）|$LOG" >> /workspace/cron/alerts/pending.txt 2>/dev/null || true
fi
exit $rc
