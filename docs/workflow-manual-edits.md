# Workflow 手改包（第六批 P1-18）

助理的 GitHub 權限不含 workflows，`.github/workflows/` 推不上去，
所以這四個檔案要你在 GitHub 網頁手動貼上。一次貼完，之後不用再改。

## 操作步驟（共貼 4 次）

1. 開 https://github.com/JimJimWu/stock_lab/tree/main/.github/workflows
2. 依序點開 `auto_run.yml`、`run_backtest.yml`、`update_tickers.yml`，
   按鉛筆圖示（Edit），全選刪除，貼上下面對應的完整內容，Commit changes。
3. 新增 `ci.yml`：在 workflows 資料夾按 Add file → Create new file，
   檔名填 `ci.yml`，貼上完整內容，Commit changes。
4. 貼完跟助理說，助理會唯讀核對 main 上的四個檔案。

## 排程時間（本次不改動，請核對換算）

| Workflow | cron (UTC) | 台灣時間 |
|---|---|---|
| auto_run | `37 6 * * 1-5` | 週一至週五 14:37（收盤後掃描） |
| run_backtest | `7 2 * * 6` | 週六 10:07 |
| update_tickers | `0 16 * * 5` | 週六 00:00（UTC 週五 16:00） |

## 這次改了什麼（共通）

- 三個會寫回 repo 的 workflow 都補 `permissions: contents: write`，
  不再靠 repo 預設值（預設若是唯讀，push 會直接失敗）。
- 三者共用同一個 `concurrency` 群組 `stock-lab-data-write`：
  同一時間只跑一個，避免手動執行與排程重疊、或掃描與回測同時寫 CSV 互撞。
  排隊中的不會被取消（`cancel-in-progress: false`），會等前一個跑完。
- push 前 `git pull --rebase`，失敗自動重試最多 3 次。
- Python 從 3.10 升到 3.12：新版 pandas / numpy / streamlit 已要求 3.11 以上，
  鎖版後的 requirements 在 3.10 上會解析失敗。
- pip install 改用與 `requirements.txt` 相同的版本範圍（只裝該 workflow
  需要的最小子集，註解有標明；改版時兩邊一起改）。
- 新增 `ci.yml`：push 到 main 或開 PR 時自動跑全部單元測試，
  並驗證 requirements.txt 能解析。機器人的資料 commit 都有 `[skip ci]`，
  不會觸發迴圈。之後每批 PR 開出來就會自動跑測試。

各檔差異：

- `auto_run.yml`：移除程式沒 import 的 `curl_cffi`、`lxml`；
  git add 只留掃描實際會寫的三個檔（拿掉 `signal_history_backtest.csv`，
  那是回測寫的）。
- `run_backtest.yml`：拿掉重複的 git add；只提交
  `signal_history_backtest.csv`（第四批後原始 `signal_history.csv` 唯讀，
  回測不再改它）。回測已不讀雲端自選股，不需要 gspread 與
  `GSPREAD_JSON` / `SHEET_URL` 環境變數，故不補。
- `update_tickers.yml`：補 permissions 與 concurrency，push 改重試迴圈。

---

## 1. `.github/workflows/auto_run.yml`（整檔取代）

```yaml
name: 全股市黑馬掃描雷達

on:
  schedule:
    # UTC 06:37 等於台灣時間 14:37。1-5 代表週一到週五。
    - cron: '37 6 * * 1-5'
  workflow_dispatch: # 允許手動隨時在網頁按下 Run workflow 測試

permissions:
  contents: write

# 與回測、名單更新共用同一群組：寫 repo 的工作同時只跑一個
concurrency:
  group: stock-lab-data-write
  cancel-in-progress: false

jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - name: 檢出程式碼
        uses: actions/checkout@v4

      - name: 設定 Python 環境
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'

      - name: 安裝必要套件
        # 最小子集，版本範圍與 requirements.txt 同步
        run: |
          pip install --upgrade pip
          pip install "yfinance>=1.9,<1.10" "pandas>=2.2,<4" "numpy>=2.0,<3" "requests>=2.32,<3"

      - name: 執行黑馬掃描
        env:
          DISCORD_WEBHOOK: ${{ secrets.DISCORD_WEBHOOK }}
        run: python -u auto_scan.py

      - name: 自動提交並更新訊號日誌
        run: |
          git config --local user.email "github-actions[bot]@users.noreply.github.com"
          git config --local user.name "github-actions[bot]"
          git add signal_history.csv tracker_state.json radar_elite.json
          if git diff --cached --quiet; then
            echo "今日暫無新訊號，無需更新日誌。"
          else
            git commit -m "📈 自動更新回測日誌: $(TZ='Asia/Taipei' date +'%Y-%m-%d %H:%M') [skip ci]"
            for i in 1 2 3; do
              git pull --rebase origin main && git push origin main && break
              echo "push 失敗，10 秒後重試 ($i/3)"
              sleep 10
            done
          fi
```

## 2. `.github/workflows/run_backtest.yml`（整檔取代）

```yaml
name: 🐎 黑馬雷達 - 量化勝率回測引擎

on:
  workflow_dispatch: # 🎯 允許您隨時在網頁上手動點擊執行
  schedule:
    - cron: '7 2 * * 6' # ⏰ UTC 週六 02:07 = 台灣時間週六早上 10:07

permissions:
  contents: write

# 與掃描、名單更新共用同一群組：寫 repo 的工作同時只跑一個
concurrency:
  group: stock-lab-data-write
  cancel-in-progress: false

jobs:
  run-backtest-engine:
    runs-on: ubuntu-latest
    steps:
      - name: 📥 下載最新資料庫
        uses: actions/checkout@v4

      - name: ⚙️ 建立 Python 運算環境
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'

      - name: 📦 安裝量化套件
        # 最小子集，版本範圍與 requirements.txt 同步。
        # 回測已不讀雲端自選股，不需要 gspread / 環境變數。
        run: |
          python -m pip install --upgrade pip
          pip install "pandas>=2.2,<4" "numpy>=2.0,<3" "yfinance>=1.9,<1.10"

      - name: 🚀 執行回測腳本
        run: python backtest_processor.py

      - name: 💾 自動存檔並推回 GitHub
        run: |
          git config --local user.email "github-actions[bot]@users.noreply.github.com"
          git config --local user.name "github-actions[bot]"
          # 原始 signal_history.csv 唯讀，只提交回測報表
          git add signal_history_backtest.csv
          if git diff --cached --quiet; then
            echo "No changes to commit"
          else
            git commit -m "📊 自動更新量化回測報表 [skip ci]"
            for i in 1 2 3; do
              git pull --rebase origin main && git push origin main && break
              echo "push 失敗，10 秒後重試 ($i/3)"
              sleep 10
            done
          fi
```

## 3. `.github/workflows/update_tickers.yml`（整檔取代）

```yaml
name: 🔄 全台股母體名單自動更新

on:
  workflow_dispatch: # 💥 允許我們從網頁上手動點擊按鈕執行
  schedule:
    # UTC 週五 16:00 = 台灣時間週六凌晨 00:00
    - cron: '0 16 * * 5'

permissions:
  contents: write

# 與掃描、回測共用同一群組：寫 repo 的工作同時只跑一個
concurrency:
  group: stock-lab-data-write
  cancel-in-progress: false

jobs:
  fetch-and-update:
    runs-on: ubuntu-latest
    steps:
      - name: 📥 檢出專案程式碼
        uses: actions/checkout@v4

      - name: 🐍 設定 Python 環境
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'

      - name: 📦 安裝必備套件
        # 最小子集，版本範圍與 requirements.txt 同步
        run: |
          python -m pip install --upgrade pip
          pip install "requests>=2.32,<3"

      - name: 🚀 執行爬蟲抓取最新名單
        run: python update_tickers.py

      - name: 💾 自動 Commit 並推送回專案
        run: |
          git config --local user.name "github-actions[bot]"
          git config --local user.email "github-actions[bot]@users.noreply.github.com"
          git add full_market_dict.json
          if git diff --cached --quiet; then
            echo "名單無變動，無需提交。"
          else
            git commit -m "🤖 自動更新：全台股母體名單 [skip ci]"
            for i in 1 2 3; do
              git pull --rebase origin main && git push origin main && break
              echo "push 失敗，10 秒後重試 ($i/3)"
              sleep 10
            done
          fi
```

## 4. `.github/workflows/ci.yml`（新增檔案）

```yaml
name: 🧪 單元測試 CI

on:
  push:
    branches: [main]
  pull_request:

permissions:
  contents: read

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - name: 📥 檢出程式碼
        uses: actions/checkout@v4

      - name: 🐍 設定 Python 環境
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'

      - name: 📦 驗證 requirements 可解析並安裝測試相依
        run: |
          python -m pip install --upgrade pip
          pip install --dry-run -r requirements.txt
          pip install "pandas>=2.2,<4" "numpy>=2.0,<3"

      - name: 🧪 執行單元測試
        run: python -m unittest discover -s tests -v
```
