# 減碳補助王-溫室氣體管理基金（預覽版）

純靜態網站（HTML／CSS／JS＋JSON 資料，Python 建置），預定掛在 https://web4.subsidyking.tw/（GitHub Pages，`CNAME`＝`web4.subsidyking.tw`）。
由仁禾管理顧問整理，非政府機關。2026-12-07 已上線（`PREVIEW=False`）：頁面可被搜尋引擎收錄，`robots.txt` 允許抓取並指向 `sitemap.xml`，並提供 `llms.txt`。若需暫時改回預覽，把 `build.py` 頂端 `PREVIEW` 改回 `True` 後重建。

## 資料流程

```
官方網站（cca.gov.tw、moenv.gov.tw、law.moj.gov.tw）
   │  scripts/fetch_news.py（HTML 解析＋關鍵字，不用 AI；失敗時保留上次資料）
   ▼
data/news.json ───────────────────────────────┐

媒體 RSS／Google News RSS／環境部新聞專區
   │  scripts/fetch_press.py（標題關鍵字白名單，只存標題＋媒體＋日期＋連結，不抓全文，不用 AI）
   ▼
data/press.json（新聞區 press.html、首頁「最新新聞」）

                                              │
/workspace/shared-data/subsidies_latest.json  │
   │  scripts/build_data.py（關鍵字篩選＋分類規則）
   ├─ data/curated_official.json（人工逐筆對照官網核對，優先）
   ▼                                          │
data/subsidies.json、data/excluded.json       │
data/carbon_fee.json（碳費參數與出處）         │
data/sources.json（資料來源登記）              ▼
                                       build.py → *.html、robots.txt（…）
```

- `data/curated_official.json`、`data/carbon_fee.json`、`data/sources.json` 是**人工核對**後的資料，每筆有出處與核對日；更新時請重新對照官方網頁。
- `fund` 欄位：`confirmed`＝官方文件明載由溫室氣體管理基金支應；`basis`＝公告引用氣候變遷因應法第33條但未寫經費科目；`unverified`＝無法確認（網頁標「未經核實」）；`other`＝其他單位／其他基金。

## 建置

```bash
python3 scripts/fetch_news.py      # 更新官方公告
python3 scripts/fetch_press.py     # 更新新聞區（媒體新聞標題與連結）
python3 scripts/build_data.py      # 更新補助總表資料
CARBON_CONTACT_EMAIL=<對外聯絡信箱> python3 build.py
python3 /workspace/shared-data/ga_inject.py --check .     # GA 檢查
python3 /workspace/shared-data/matrix/isolation.py web4.subsidyking.tw .
```

對外聯絡信箱（仁禾小廣告第二行、mailto、JSON-LD）**不寫死在程式裡**，建置時由環境變數 `CARBON_CONTACT_EMAIL` 提供；沒設會直接中止。
測試版面可加 `CARBON_OUT_DIR=<資料夾>` 把成品輸出到別處而不動 repo。

## 每日更新流程（`update.sh`）

`update.sh` 依序：取 repo 鎖（`/workspace/handoff/repo_lock.sh carbon-subsidy carbon`）→ `fetch_news.py` → `fetch_press.py` → `build_data.py` → `build.py`（`CARBON_CONTACT_EMAIL=tommyliu2009@gmail.com`）→ `ga_inject.py`＋`--check` → `isolation.py web4.subsidyking.tw` → `ad_check`（逐頁 check_ad／check_ad_blocks／check_name／check_ga）→ 有變動才 `commit`＋`push`。任一檢查失敗即中止、不推送。`DRY_RUN=1 ./update.sh` 只做到檢查為止。
**預覽期間尚未排程**：何時排程由 Grok Bot 決定；請勿手動執行 push。

新聞區（`fetch_press.py`）規則：來源＝環境部新聞專區＋各媒體公開 RSS＋Google News RSS 關鍵字搜尋；標題需命中關鍵字白名單並排除無關主題；依網址與標題相似度去重；保留近 90 天、最多 150 則；只存標題、媒體、日期、連結、命中關鍵字。來源失敗就跳過並保留舊資料；舊 JSON 讀不出來時中止（結束碼 2）；寫檔採 .tmp → 驗證 → `os.replace`。

## 預覽 → 上線要改什麼

1. `build.py` 頂端 `PREVIEW = True` 改成 `False`，重新建置：移除 `noindex`、`robots.txt` 改為允許並指向 sitemap、產生 `sitemap.xml` 與 `llms.txt`。
2. 在部署流程（git add 之前）加入 `ga_inject.py`（模板已內建 GA，此為保險）與 `isolation.py` 檢查；並設定每日 `fetch_news.py` → `build_data.py` → `build.py` 排程。
3. 上線時才處理矩陣設定（`matrix.json`、`matrix_apply.py`），預覽版不要執行。
4. 設定 web4 的 GitHub Pages 與 DNS（`web4.subsidyking.tw` 目前是轉址頁／保留位，需先確認舊轉址 repo 的處理）。

## 目錄

| 路徑 | 說明 |
|---|---|
| `build.py` | 產生 7 個內容頁（含新聞區 `press.html`）＋404、CNAME、robots（上線時另有 sitemap、llms） |
| `update.sh` | 每日更新流程（預覽期間未排程） |
| `scripts/build_data.py` | 補助資料合併與分類 |
| `scripts/fetch_news.py` | 官方公告抓取（規則式） |
| `scripts/fetch_press.py` | 新聞區抓取（RSS／Google News RSS／環境部新聞專區，規則式） |
| `assets/` | `style.css`（琥珀＋深灰，無藍綠）、`app.js`、`press.js`（篩選）、`calc.js`（碳費試算） |
| `data/` | 資料與來源登記 |
