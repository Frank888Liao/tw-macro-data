#!/usr/bin/env python3
"""
期交所資料補齊下載（在你自己的電腦上執行；期交所擋雲端與 GitHub）

會下載：
  1. 臺指選擇權 Put/Call 比（2004 年起）                    → pcr.csv
  2. 個股期貨＋ETF 期貨每日行情（2010 年起，所有標的）        → sf/YYYYMM.csv.gz
     為了控制檔案大小，只保留「一般時段」與每個標的最近 2 個到期月份；
     台指期（TX／MTX／TMF）你之前已經下載過，這裡略過。

用法：
  1. 把這個檔案放在任何資料夾
  2. 在資料夾網址列輸入 cmd 按 Enter，再輸入：py download_taifex_more.py
  3. 第一次約 30～60 分鐘（每 1.5 秒一次請求）。中斷了重跑會接著下載，已完成的月份跳過。
  4. 完成後同一個資料夾出現 taifex_more.zip → 上傳給 Claude
     失敗時會留下 taifex_debug.txt → 上傳給 Claude

只連期交所官網（www.taifex.com.tw），不需要帳號密碼。
"""
import csv, datetime as dt, gzip, io, os, sys, time, zipfile


def _pause():
    if os.name == "nt":
        try: input("\n按 Enter 關閉視窗…")
        except EOFError: pass


try:
    import requests
except ImportError:
    import subprocess
    print("找不到 requests，自動安裝中…")
    subprocess.call([sys.executable, "-m", "pip", "install", "--user", "requests"])
    try: import requests
    except ImportError:
        print("無法安裝 requests，請執行：py -m pip install requests"); _pause(); sys.exit(1)

BASE = "https://www.taifex.com.tw/cht/3/"
S = requests.Session()
S.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"})
OUT = "taifex_more"; SLEEP = 1.5
INDEX_FUT = {"TX", "MTX", "TMF", "MXF", "TXF"}          # 已經有的台指期類
DEBUG = []


def dec(b):
    for enc in ("cp950", "big5", "utf-8-sig"):
        try: return b.decode(enc)
        except UnicodeDecodeError: pass
    return b.decode("cp950", errors="replace")


def log_debug(msg):
    """失敗細節立刻寫檔（中途按 Ctrl+C 也看得到）"""
    if len(DEBUG) >= 12: return
    DEBUG.append(msg)
    with open("taifex_debug.txt", "a", encoding="utf-8") as f: f.write(msg + "\n" + "-" * 60 + "\n")


def post(endpoint, form, tag, referer):
    """依序試：帶 Referer、不帶 Referer（11 月成功的舊程式不帶）"""
    for hdr in ({"Referer": BASE + referer}, {}):
        for k in range(2):
            try:
                r = S.post(BASE + endpoint, data=form, timeout=90, headers=hdr)
                t = dec(r.content)
                if r.status_code == 200 and not t.lstrip().lower().startswith(("<!doctype", "<html", "<script")) and "," in t:
                    return t
                log_debug(f"{tag} {endpoint} {form} Referer={'有' if hdr else '無'}\nHTTP {r.status_code}\n{t[:1500]}")
                break
            except requests.RequestException as e:
                log_debug(f"{tag} 連線錯誤：{e}"); time.sleep(5 * (k + 1))
        time.sleep(SLEEP)
    return None


def earliest(probe, lo_year, hi_date):
    """找最早有資料的年份：先確認最近一個月可以，再逐年往回（每年測 6 月）"""
    if not probe(hi_date.replace(day=1) - dt.timedelta(days=1)): return None
    for y in range(lo_year, hi_date.year + 1):
        if probe(dt.date(y, 6, 30)): return dt.date(y, 1, 1)
    return dt.date(hi_date.year, 1, 1)


def months(a, b):
    d = a.replace(day=1)
    while d <= b:
        nxt = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        yield max(d, a), min(nxt - dt.timedelta(days=1), b)
        d = nxt


def fmt(d): return d.strftime("%Y/%m/%d")


# ───────── 1. P/C ─────────
def get_pcr(today):
    print("\n== 1. 臺指選擇權 Put/Call 比（2004 起）==")
    raw = os.path.join(OUT, "pcr_raw"); os.makedirs(raw, exist_ok=True)
    def probe(d):
        a = d.replace(day=1); t = post("pcRatioDown", {"queryStartDate": fmt(a), "queryEndDate": fmt(d)}, f"P/C 測試 {a:%Y-%m}", "pcRatio")
        time.sleep(SLEEP); return bool(t and len(t.splitlines()) > 2)
    start = dt.date(2004, 1, 1) if os.listdir(raw) else earliest(probe, 2004, today)
    if start is None:
        print("  P/C 下載點現在不能用（連最近一個月都失敗），先跳過。細節在 taifex_debug.txt"); return
    print(f"  P/C 從 {start:%Y-%m} 開始有資料")
    fail = 0
    for a, b in months(start, today):
        p = os.path.join(raw, f"{a:%Y%m}.csv")
        if os.path.exists(p) and os.path.getsize(p) > 50 and b < today.replace(day=1): continue
        t = post("pcRatioDown", {"queryStartDate": fmt(a), "queryEndDate": fmt(b)}, f"P/C {a:%Y-%m}", "pcRatio")
        time.sleep(SLEEP)
        if not t: fail += 1; print(f"  ! {a:%Y-%m} 失敗");
        else: open(p, "w", encoding="utf-8", newline="").write(t); print(f"  P/C {a:%Y-%m}")
        if fail >= 6: print("  P/C 連續失敗太多次，先跳過（細節在 taifex_debug.txt）"); break
    header, rows = None, []
    for fn in sorted(os.listdir(raw)):
        rd = csv.reader(open(os.path.join(raw, fn), encoding="utf-8")); h = next(rd, None)
        if h: header = header or [c.strip() for c in h]; rows += [[c.strip() for c in r] for r in rd if r and any(r)]
    if header:
        w = csv.writer(open(os.path.join(OUT, "pcr.csv"), "w", encoding="utf-8", newline="")); w.writerow(header); w.writerows(rows)
        print(f"  pcr.csv：{len(rows)} 列")


# ───────── 2. 個股期每日行情 ─────────
def keep_rows(text):
    """只留：非台指期類、一般時段、單一月份合約（不含價差單、週契約）、每個標的每天最近 2 個到期月份"""
    rd = csv.reader(io.StringIO(text)); h = next(rd, None)
    if not h: return None, []
    h = [c.strip() for c in h]
    try:
        i_d, i_c, i_m = h.index("交易日期"), h.index("契約"), h.index("到期月份(週別)")
        i_s = h.index("交易時段") if "交易時段" in h else None
    except ValueError:
        return h, None
    by = {}
    for r in rd:
        if len(r) <= i_m: continue
        c = r[i_c].strip(); m = r[i_m].strip()
        if c in INDEX_FUT or "/" in m or not m.isdigit(): continue
        if i_s is not None and r[i_s].strip() not in ("一般", ""): continue
        by.setdefault((r[i_d].strip(), c), []).append([x.strip() for x in r])
    out = []
    for k in sorted(by):
        out += sorted(by[k], key=lambda x: x[i_m])[:2]
    return h, out


def get_sf(today):
    print("\n== 2. 個股期貨每日行情（2010 起）==")
    folder = os.path.join(OUT, "sf"); os.makedirs(folder, exist_ok=True)
    last = today.replace(day=1) - dt.timedelta(days=1)
    probe = None
    for cid in ("all", "ALL", ""):
        t = post("futDataDown", {"down_type": "1", "commodity_id": cid, "commodity_id2": "", "queryStartDate": fmt(last.replace(day=1)),
                                 "queryEndDate": fmt(last)}, f"個股期測試 ({cid or '空白'})", "futDailyMarketView")
        time.sleep(SLEEP)
        if t and len(t.splitlines()) > 50: probe = cid; break
    if probe is None:
        print("  個股期下載點現在不能用（最近一個月也失敗），先跳過。細節在 taifex_debug.txt"); return
    print(f"  個股期下載點可用（契約代號「{probe or '空白'}」）")
    fail = ok = 0
    for a, b in months(dt.date(2010, 1, 1), today):
        p = os.path.join(folder, f"{a:%Y%m}.csv.gz")
        if os.path.exists(p) and b < today.replace(day=1): continue
        t = None
        for cid in (probe,):
            t = post("futDataDown", {"down_type": "1", "commodity_id": cid, "commodity_id2": "",
                                     "queryStartDate": fmt(a), "queryEndDate": fmt(b)}, f"個股期 {a:%Y-%m} ({cid or '空白'})", "futDailyMarketView")
            time.sleep(SLEEP)
            if t and len(t.splitlines()) > 50: break
        if not t:
            fail += 1; print(f"  ! {a:%Y-%m} 失敗")
            if fail >= 3 and ok == 0: print("  個股期連續失敗 3 個月，先停止（請上傳 taifex_debug.txt）"); return
            continue
        h, rows = keep_rows(t)
        if rows is None:
            DEBUG.append(f"個股期 {a:%Y-%m} 欄位看不懂：{h}\n{t[:600]}\n"); fail += 1; continue
        with gzip.open(p, "wt", encoding="utf-8", newline="") as f:
            w = csv.writer(f); w.writerow(h); w.writerows(rows)
        ok += 1; print(f"  個股期 {a:%Y-%m}  {len(rows):>6} 列（{len({r[1] for r in rows})} 個標的）")


def main():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists("taifex_debug.txt"): os.remove("taifex_debug.txt")
    today = dt.date.today()
    try: S.get(BASE + "futDailyMarketView", timeout=60)   # 先開一次網頁拿 cookie
    except requests.RequestException as e: print("! 連不到期交所：", e)
    get_pcr(today)
    get_sf(today)
    if DEBUG:
        print("\n有部分失敗，細節在 taifex_debug.txt（也已放進 zip）")
    with zipfile.ZipFile("taifex_more.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(OUT):
            for fn in files:
                if root.endswith("pcr_raw"): continue
                p = os.path.join(root, fn); z.write(p, os.path.relpath(p, OUT))
        if DEBUG: z.writestr("taifex_debug.txt", "\n".join(DEBUG))
        z.writestr("summary.txt", f"下載時間 {dt.datetime.now():%Y-%m-%d %H:%M}")
    print(f"\n完成！請把 {os.path.abspath('taifex_more.zip')} 上傳給 Claude。")


if __name__ == "__main__":
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    try: main()
    except KeyboardInterrupt: print("\n已中斷。重跑會從沒下載完的月份繼續。")
    except Exception:
        import traceback; traceback.print_exc(); print("\n發生錯誤，請把上面的訊息複製給 Claude。")
    _pause()
