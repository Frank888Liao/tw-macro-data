#!/usr/bin/env python3
"""證交所休市日程 → data/holidays.json（2027-01-01，資料時效檢查用）
來源：證交所 OpenAPI holidaySchedule。只保留「市場無交易」的日子；「開始交易」「最後交易」那種是交易日，排除。
抓不到時保留原本的清單（手動加的日子不會被刪），所以排程失敗不影響既有資料。"""
import json, os, re, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "holidays.json")
URL = "https://openapi.twse.com.tw/v1/holidaySchedule/holidaySchedule"


def to_iso(s):
    s = re.sub(r"\D", "", str(s))
    if len(s) == 7: return f"{int(s[:3]) + 1911}-{s[3:5]}-{s[5:]}"      # 民國 1160101
    if len(s) == 8: return f"{s[:4]}-{s[4:6]}-{s[6:]}"
    return None


def main():
    old = set(json.load(open(OUT, encoding="utf-8"))) if os.path.exists(OUT) else set()
    try:
        rows = json.loads(urllib.request.urlopen(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read().decode("utf-8"))
    except Exception as e:                                                  # noqa
        print("抓不到證交所休市日程，保留原清單：", e); return
    new = set()
    for r in rows:
        name = " ".join(str(v) for k, v in r.items() if k.lower() in ("name", "description", "weekday") or "名稱" in k or "說明" in k)
        date = next((to_iso(v) for k, v in r.items() if "date" in k.lower() or "日期" in k), None)
        if not date: continue
        if "開始交易" in name or "最後交易" in name: continue              # 這些是交易日
        new.add(date)
    merged = sorted(old | new)
    json.dump(merged, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(f"休市日 {len(merged)} 天（新增 {len(new - old)}）")


if __name__ == "__main__":
    main()
