#!/usr/bin/env bash
# 每日更新流程（預覽版：尚未排程，也不要手動執行 push，由 Grok Bot 決定何時排程）。
# 仿 /workspace/energy-subsidy/deploy.sh。順序：
#   鎖 → fetch_news → fetch_press → build_data → build → ga_inject → isolation → ad_check → 有變動才 commit＋push
# 設 DRY_RUN=1 或未設 ENABLE_PUSH=1 時做到檢查為止，不 commit、不 push。
set -euo pipefail
cd "$(dirname "$0")"
source /workspace/handoff/repo_lock.sh carbon-subsidy carbon   # 程式鎖＋AI 鎖（RULES §7、§14）

export CARBON_CONTACT_EMAIL="tommyliu2009@gmail.com"   # RULES §2 指定的仁禾公開聯絡信箱（非機密）

# 來源暫時失敗時兩支抓取腳本會保留舊資料並結束碼 0；舊檔讀不出來時結束碼 2 → 中止（set -e）
python3 scripts/fetch_news.py
python3 scripts/fetch_press.py
python3 scripts/build_data.py
python3 build.py

python3 /workspace/shared-data/ga_inject.py . || { echo "⛔ GA 補入失敗，中止" >&2; exit 1; }
python3 /workspace/shared-data/ga_inject.py --check . || { echo "⛔ GA 檢查失敗，中止" >&2; exit 1; }
python3 /workspace/shared-data/matrix/isolation.py web4.subsidyking.tw . || { echo "⛔ 隔離檢查失敗，中止" >&2; exit 1; }
python3 -I - <<'PY' || { echo "⛔ ad_check／姓名／GA 檢查失敗，中止" >&2; exit 1; }
import sys, glob
sys.path.insert(0, '/workspace/security')
import ad_check as a
host, bad = 'web4.subsidyking.tw', 0
for f in sorted(glob.glob('*.html')):
    h = open(f, encoding='utf-8').read()
    for name, r in (('check_ad', a.check_ad(h)), ('check_ad_blocks', a.check_ad_blocks(h)), ('check_name', a.check_name(host, h)), ('check_ga', a.check_ga(host, h))):
        if r: bad += 1; print(f, name, r)
sys.exit(1 if bad else 0)
PY
if grep -Eqe 'drive\.google|docs\.google|user_files' -e "$(printf '\u5289\u975c\u6e21|\u806f\u667a')" *.html assets/* data/*.json; then echo "ERROR: 偵測到私人資料或禁用字串" >&2; exit 1; fi

[ "${DRY_RUN:-0}" = "1" ] && { echo "DRY_RUN：檢查通過，未 commit／push"; exit 0; }
# 預設不推送：預覽期間要明確設 ENABLE_PUSH=1（由 Grok Bot 排程時才設）
[ "${ENABLE_PUSH:-0}" = "1" ] || { echo "ENABLE_PUSH 未設定：檢查通過，未 commit／push"; exit 0; }
[ "$(git rev-parse --abbrev-ref HEAD)" = "main" ] || { echo "⛔ 目前分支不是 main，中止" >&2; exit 1; }
git add -- '*.html' assets data CNAME robots.txt README.md
git diff --cached --quiet && { echo "無變動"; exit 0; }
git -c user.name=tommyliu2009 -c user.email=tommyliu2009@users.noreply.github.com commit -qm "資料更新 $(TZ=Asia/Taipei date '+%Y-%m-%d %H:%M')"
git push -q origin main
echo 已部署
