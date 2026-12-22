#!/usr/bin/env python3
"""
小雞單字漫畫館｜字庫整合與自動匯入腳本

功能：
1. 合併下載回來的 JSON / CSV 字庫（會考 cap_vocab_1316.json、學測 gsat_vocab_8799.json、
   多益 toeic_vocab_6730.json，以及任何已補完漫畫對話的示範檔如 gsat_level3_comic_demo_20.json）。
2. 自動依 (category, word) 去重，保留資訊最完整（有偏義、常用對話、偏義對話）的版本。
3. 匯出單一合併檔 all_wordlists_merged.json（可直接拖進網頁版「匯入 CSV / JSON」）。
4. （選用）加上 --inject-html <chick_vocab_comic.html> 直接把字庫寫進 HTML 檔產生獨立離線版。
5. （選用）加上 --enrich-gemini 透過環境變數 GEMINI_API_KEY 分批呼叫 Gemini API，
   自動補齊偏義（secondary）與黃色小雞雙段漫畫對話（支援斷點續跑 checkpoint）。

使用範例：
  # 1) 僅合併所有字庫（預設）
  python3 import_wordlists_to_app.py

  # 2) 合併並直接注入到 HTML（會自動幫你把單頁渲染數量限制為前 60 筆避免瀏覽器卡頓）
  python3 import_wordlists_to_app.py --inject-html chick_vocab_comic.html --out chick_vocab_comic_full.html

  # 3) 用 Gemini API 幫指定分類補齊前 50 個字的偏義與小雞漫畫對話
  export GEMINI_API_KEY="你的API_KEY"
  python3 import_wordlists_to_app.py --enrich-gemini --category "學測 1-6 級" --level "LEVEL 3" --limit 50
"""

import argparse
import csv
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

REQUIRED_KEYS = [
    "word", "ipa", "pos", "category", "level",
    "meaning", "secondary",
    "commonQEn", "commonQZh", "commonAEn", "commonAZh",
    "qEn", "qZh", "aEn", "aZh",
]

DEFAULT_FILES = [
    "cap_vocab_1316.json",
    "gsat_vocab_8799.json",
    "toeic_vocab_6730.json",
    "gsat_level3_comic_demo_20.json",
]

CATEGORY_ALIAS = {
    "會考國中": "會考 1200 字",
}


def load_file(path: Path) -> list[dict]:
    if not path.exists():
        print(f"  [略過] 找不到檔案：{path}")
        return []
    if path.suffix.lower() == ".json":
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else [data]
    elif path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    else:
        print(f"  [略過] 不支援的格式：{path}")
        return []


def normalize_row(raw: dict, idx: int, source_tag: str) -> dict | None:
    word = str(raw.get("word") or "").strip()
    if not word:
        return None
    row = {k: str(raw.get(k) or "").strip() for k in REQUIRED_KEYS}
    row["category"] = CATEGORY_ALIAS.get(row["category"], row["category"]) or "學測 1-6 級"
    row["id"] = str(raw.get("id") or f"{source_tag}-{idx}")
    return row


def richness_score(row: dict) -> int:
    score = 0
    for k in ("ipa", "meaning", "secondary", "commonQEn", "commonAEn", "qEn", "aEn"):
        if row.get(k):
            score += 1
    return score


def merge_wordlists(input_paths: list[Path]) -> list[dict]:
    merged: dict[tuple[str, str], dict] = {}
    total_raw = 0
    for p in input_paths:
        items = load_file(p)
        if not items:
            continue
        source_tag = re.sub(r"[^a-zA-Z0-9]+", "_", p.stem).strip("_").lower()
        print(f"  [讀取] {p.name}：{len(items):,} 筆")
        total_raw += len(items)
        for i, raw in enumerate(items):
            row = normalize_row(raw, i, source_tag)
            if not row:
                continue
            key = (row["category"], row["word"].lower())
            prev = merged.get(key)
            if prev is None or richness_score(row) > richness_score(prev):
                merged[key] = row
    result = list(merged.values())
    print(f"\n合併完成：原始共 {total_raw:,} 筆，去重後剩 {len(result):,} 筆。")
    return result


def enrich_with_gemini(
    rows: list[dict],
    api_key: str,
    model: str,
    category: str | None,
    level: str | None,
    limit: int,
    checkpoint_path: Path,
) -> list[dict]:
    targets = []
    for idx, r in enumerate(rows):
        if category and r["category"] != category:
            continue
        if level and r["level"] != level:
            continue
        if r.get("secondary") and r.get("commonAEn") and r.get("aEn"):
            continue
        targets.append(idx)

    if not targets:
        print("沒有需要補齊對話的單字。")
        return rows

    targets = targets[:limit]
    print(f"\n準備透過 Gemini ({model}) 補齊 {len(targets)} 筆單字的偏義與雙段漫畫對話...")

    endpoint = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )

    batch_size = 5
    for start in range(0, len(targets), batch_size):
        chunk_indices = targets[start : start + batch_size]
        chunk_words = [
            {
                "word": rows[i]["word"],
                "pos": rows[i]["pos"],
                "meaning": rows[i]["meaning"],
            }
            for i in chunk_indices
        ]
        prompt = (
            "你是幽默的美漫編劇（類似加菲貓風格），主角是「愛吐槽又愛睡覺的黃色小雞」和「無奈的主人」。\n"
            "請為以下英文單字補上：音標(ipa)、偏義/熟詞生義(secondary，若沒有冷門偏義請填寫常見搭配詞或進階用法)、"
            "第一段常用字一問一答對話(commonQEn/commonQZh/commonAEn/commonAZh)、"
            "第二段偏義字一問一答對話(qEn/qZh/aEn/aZh)。\n"
            "必須只回傳 JSON 陣列，順序與輸入完全一致：\n"
            + json.dumps(chunk_words, ensure_ascii=False)
        )
        payload = json.dumps(
            {
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json"},
            }
        ).encode("utf-8")

        req = urllib.request.Request(
            endpoint,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            text = body["candidates"][0]["content"]["parts"][0]["text"]
            enriched = json.loads(text)
            for idx, item in zip(chunk_indices, enriched):
                for k in (
                    "ipa", "secondary",
                    "commonQEn", "commonQZh", "commonAEn", "commonAZh",
                    "qEn", "qZh", "aEn", "aZh",
                ):
                    if item.get(k):
                        rows[idx][k] = str(item[k]).strip()
            print(f"  [進度] 已完成 {min(start + batch_size, len(targets))} / {len(targets)}")
            with checkpoint_path.open("w", encoding="utf-8") as f:
                json.dump(rows, f, ensure_ascii=False, indent=2)
            time.sleep(0.8)
        except (urllib.error.URLError, KeyError, json.JSONDecodeError) as e:
            print(f"  [警告] 批次 {start} 失敗：{e}（已存檔於 {checkpoint_path}，稍後重跑會自動續傳）")
            break

    return rows


def inject_into_html(html_path: Path, out_html_path: Path, rows: list[dict]) -> None:
    html = html_path.read_text(encoding="utf-8")
    pattern = re.compile(r"const BUILTIN_WORDS = \[.*?\];", re.DOTALL)
    if not pattern.search(html):
        raise ValueError("在 HTML 中找不到 `const BUILTIN_WORDS = [...];` 區塊")

    # 確保 CATEGORIES 含有會考分類
    if '"會考 1200 字"' not in html:
        html = html.replace(
            '"全部類別",\n',
            '"全部類別",\n      "會考 1200 字",\n',
            1,
        )

    # 替換內建字庫
    embedded = json.dumps(rows, ensure_ascii=False)
    html = pattern.sub(f"const BUILTIN_WORDS = {embedded};", html, count=1)

    # 避免上萬筆單字一次塞進 DOM 卡頓：單頁預設只渲染前 40 筆
    old_map = "      grid.innerHTML = list.map((item) => {"
    if old_map in html and "const MAX_RENDER = 40;" not in html:
        html = html.replace(
            '      summary.textContent = `顯示 ${list.length} 個單字`;',
            '      const MAX_RENDER = 40;\n      const visibleList = list.slice(0, MAX_RENDER);\n      summary.textContent = list.length > MAX_RENDER ? `顯示前 ${MAX_RENDER} / ${list.length} 個單字（請善用搜尋或分類篩選）` : `顯示 ${list.length} 個單字`;',
            1,
        )
        html = html.replace(old_map, "      grid.innerHTML = visibleList.map((item) => {", 1)

    out_html_path.write_text(html, encoding="utf-8")
    print(f"已將 {len(rows):,} 筆單字注入：{out_html_path}（{out_html_path.stat().st_size / 1024 / 1024:.2f} MB）")


def main():
    parser = argparse.ArgumentParser(description="整合下載的英文字庫並匯入小雞單字漫畫館")
    parser.add_argument(
        "--files",
        nargs="*",
        default=DEFAULT_FILES,
        help="要合併的 JSON / CSV 檔案清單（預設讀取會考、學測、多益與 Level 3 示範檔）",
    )
    parser.add_argument(
        "--output-json",
        default="all_wordlists_merged.json",
        help="合併後輸出的 JSON 檔名",
    )
    parser.add_argument(
        "--inject-html",
        default=None,
        help="選填：指定 chick_vocab_comic.html 路徑，直接把合併字庫內嵌進網頁",
    )
    parser.add_argument(
        "--out",
        default="chick_vocab_comic_full.html",
        help="搭配 --inject-html 使用的輸出 HTML 檔名",
    )
    parser.add_argument(
        "--enrich-gemini",
        action="store_true",
        help="使用 GEMINI_API_KEY 批次補齊偏義與黃色小雞漫畫對話",
    )
    parser.add_argument("--model", default="gemini-2.5-flash", help="Gemini 模型名稱")
    parser.add_argument("--category", default=None, help="僅補齊指定分類")
    parser.add_argument("--level", default=None, help="僅補齊指定級距（如 LEVEL 3）")
    parser.add_argument("--limit", type=int, default=20, help="本次最多補齊幾筆單字")
    args = parser.parse_args()

    paths = [Path(f) for f in args.files]
    rows = merge_wordlists(paths)

    out_json = Path(args.output_json)
    if args.enrich_gemini:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise SystemExit("錯誤：請先設定環境變數 GEMINI_API_KEY 再使用 --enrich-gemini")
        rows = enrich_with_gemini(
            rows=rows,
            api_key=api_key,
            model=args.model,
            category=args.category,
            level=args.level,
            limit=args.limit,
            checkpoint_path=out_json,
        )

    with out_json.open("w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    print(f"已輸出合併 JSON：{out_json}（{out_json.stat().st_size / 1024 / 1024:.2f} MB）")

    if args.inject_html:
        inject_into_html(Path(args.inject_html), Path(args.out), rows)


if __name__ == "__main__":
    main()
