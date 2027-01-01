#!/usr/bin/env python3
"""期交所官方 OpenAPI（openapi.taifex.com.tw，政府資料開放授權，免費）每日存檔（2027-01-01）
期交所網站 2027-01 起加了 Cloudflare 機器人檢查，程式下載（futDataDown／pcRatioDown）被擋；OpenAPI 是官方給程式用的介面。
多數端點只提供最近的資料 → 每天存，累積成歷史。
用法：python scripts/fetch_taifex_api.py probe   列出所有端點並測試（印筆數與日期範圍）
      python scripts/fetch_taifex_api.py daily   存 KEEP 清單的端點到 data/taifex_api/{端點}/YYYY-MM-DD.json"""
import datetime as dt, json, os, re, sys, time, urllib.request

BASE = "https://openapi.taifex.com.tw/v1"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "taifex_api")
UA = {"User-Agent": "Mozilla/5.0 (research; tw-macro-data)", "Accept": "application/json"}
TZ = dt.timezone(dt.timedelta(hours=8))
KEEP = []   # probe 之後填入要每天存的端點


def get(path):
    return urllib.request.urlopen(urllib.request.Request(BASE + path, headers=UA), timeout=90).read()


def paths():
    sw = json.loads(urllib.request.urlopen(urllib.request.Request("https://openapi.taifex.com.tw/swagger.json", headers=UA), timeout=90).read())
    return [(p, (v.get("get") or {}).get("summary", "")) for p, v in sw.get("paths", {}).items()]


def date_range(js):
    ds = set()
    for r in js if isinstance(js, list) else []:
        for k, v in r.items():
            if re.search(r"date|日期", k, re.I) and re.match(r"^\d{7,8}$|^\d{4}[/-]\d", str(v)): ds.add(str(v))
    return (min(ds), max(ds), len(ds)) if ds else None


def probe():
    ps = paths(); print(f"共 {len(ps)} 個端點")
    for p, s in ps:
        try:
            js = json.loads(get(p).decode("utf-8-sig")); n = len(js) if isinstance(js, list) else 1
            print(f"{p}\t{s}\t{n} 筆\t日期 {date_range(js)}\t欄位 {list(js[0])[:12] if isinstance(js, list) and js else ''}")
        except Exception as e: print(f"{p}\t{s}\t失敗 {e}")            # noqa
        time.sleep(0.5)


def daily():
    today = dt.datetime.now(TZ).date().isoformat()
    for p in KEEP:
        try:
            b = get(p); d = os.path.join(OUT, p.strip("/").replace("/", "_")); os.makedirs(d, exist_ok=True)
            open(os.path.join(d, f"{today}.json"), "wb").write(b); print(f"{p}：{len(b)} bytes")
        except Exception as e: print(f"! {p}：{e}")                       # noqa
        time.sleep(0.5)


if __name__ == "__main__":
    {"probe": probe, "daily": daily}[sys.argv[1] if len(sys.argv) > 1 else "probe"]()
