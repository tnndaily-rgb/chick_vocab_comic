# 小雞單字漫畫館（Chick Vocab Comic）完整打包檔

收錄完整互動網頁 App（內建 **14,522 個去重單字**）、24 字輕量示範版、會考／學測／多益開源字庫（CSV / JSON），以及字庫合併與 Gemini API 批次生成漫畫對話的 Python 腳本。

## 打包檔案清單

- `index.html`：完整版 App（內建 14,522 字，可直接用瀏覽器開啟或拖曳部署至靜態主機）。
  - 含搜尋、分類篩選、收藏與已學會追蹤（存於瀏覽器 `localStorage`）、熟詞生義隨堂測驗、語音發音、雙段漫畫一問一答（先常用字對話、後偏義字對話）、以及檔案拖曳匯入 CSV / JSON 功能。
  - 已將含完整雙段漫畫對話的單字排在最前面，每頁預設顯示 40 筆並支援「載入更多」。
- `chick_vocab_comic_mvp_24.html`：輕量 24 字示範版（涵蓋八大官方題庫分類各 3 字，皆附完整偏義與雙段漫畫對話）。
- `wordlists/`：字庫檔案（皆為 UTF-8 編碼，可直接匯入 App）
  - `all_wordlists_merged.json`：合併去重總字庫（**14,522 筆**）
  - `cap_vocab_1316.csv` / `.json`：會考國中字彙（**1,316 筆**，國一 362 / 國二 449 / 國三 505）
  - `gsat_vocab_8799.csv` / `.json`：學測 1–6 級字彙（**8,799 筆**）
  - `toeic_vocab_6730.csv` / `.json`：多益 450–900+ 分級字彙（**6,730 筆**，附繁中意思與雙語例句）
  - `gsat_level3_comic_demo_20.csv` / `.json`：學測 Level 3 熟詞生義雙段漫畫示範檔（**20 筆**）
- `scripts/import_wordlists_to_app.py`：字庫整合、HTML 注入與 Gemini API 批次補齊漫畫對話腳本。

## 快速使用

### 1. 本機直接開啟
雙擊 `index.html`（建議使用 Chrome / Safari / Edge 以獲得最佳 `speechSynthesis` 英文語音朗讀效果）。

### 2. 部署成公開網址
- **Netlify Drop**：直接將本資料夾（或單獨的 `index.html`）拖曳上傳即可取得網址。
- **GitHub Pages**：上傳到 GitHub Repository 後，於 Settings → Pages 選擇對應分支即可上線。
- **Firebase Hosting**：將 `index.html` 放進 `public/` 目錄後執行 `firebase deploy`。

### 3. 執行 Python 腳本（合併或批次補齊漫畫對話）
僅使用 Python 3 標準函式庫，無需額外安裝套件。若要使用 `--enrich-gemini` 自動產生偏義與黃色小雞對話，請先設定環境變數 `GEMINI_API_KEY`：

```bash
cd wordlists

# 1) 重新合併所有 JSON / CSV 字庫
python3 ../scripts/import_wordlists_to_app.py

# 2) 將合併字庫注入 HTML，產生更新後的獨立版
python3 ../scripts/import_wordlists_to_app.py --inject-html ../chick_vocab_comic_mvp_24.html --out ../index.html

# 3) 呼叫 Gemini API 分批補齊偏義與雙段漫畫對話（支援斷點續跑）
export GEMINI_API_KEY="你的_API_KEY"
python3 ../scripts/import_wordlists_to_app.py --enrich-gemini --category "學測 1-6 級" --level "LEVEL 3" --limit 50
```

## 資料來源與授權

- **會考（國中字彙）與學測（1–6 級字彙）**：整理自 GitHub 開源專案 `AppPeterPan/TaiwanSchoolEnglishVocabulary`。
- **多益（TOEIC 6,730 字）**：來源為「**印帳多益單字資料集（紫芙數位）**」（`syusuke520/phrase-ledger-toeic-words`），採 **CC BY-SA 4.0** 授權（選字依據 NGSL、TSL、BSL、NAWL）。使用或分享時請標示出處並以相同授權分享。
- **網頁框架**：使用 Tailwind CSS CDN（`3.4.17`）載入樣式，語音功能使用瀏覽器內建 Web Speech API。
