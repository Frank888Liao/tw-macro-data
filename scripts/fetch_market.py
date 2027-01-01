#!/usr/bin/env python3
"""全市場每日收盤行情永久保存（2027-01-01，資料庫擴充第二批；消除倖存者偏差的基礎）

每天上市（證交所 MI_INDEX）＋上櫃（櫃買 dailyQuotes）**所有**股票、ETF 的開高低收量值，包含之後下市的股票。
產出：data/tw/market_daily/YYYY-MM.csv.gz（每月一檔，gzip 壓縮）
  欄位：date,mkt,code,name,open,high,low,close,volume,value（只留股票、ETF、特別股、TDR；不含權證、ETN）
  mkt＝TWSE（上市）／TPEX（上櫃）；volume＝成交股數；value＝成交金額（元）；價格未還原權息（還原用 data/corp/exdiv_twse.csv）
用法：
  python scripts/fetch_market.py daily               最近 5 個平日（排程用；已有的日子跳過）
  python scripts/fetch_market.py year 2004            回補一整年（GitHub 每年一個平行工作）
  python scripts/fetch_market.py range 2004-02 2004-06
證交所、櫃買同一 IP 請求太密會被暫時封鎖：沿用 fetch_tw.py 的每次間隔 3 秒。"""
import csv, datetime as dt, gzip, io, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import fetch_tw as T

OUT = os.path.join(HERE, "..", "data", "tw", "market_daily")
H = ["date", "mkt", "code", "name", "open", "high", "low", "close", "volume", "value"]


def path(y, m):
    return os.path.join(OUT, f"{y:04d}-{m:02d}.csv.gz")


def load_month(y, m):
    p = path(y, m)
    if not os.path.exists(p): return {}
    rows = {}
    with gzip.open(p, "rt", encoding="utf-8") as f:
        for r in csv.DictReader(f): rows.setdefault(r["date"], []).append(r)
    return rows


def save_month(y, m, rows):
    os.makedirs(OUT, exist_ok=True)
    buf = io.StringIO(); w = csv.DictWriter(buf, H); w.writeheader()
    for d in sorted(rows):
        for r in sorted(rows[d], key=lambda x: (x["mkt"], x["code"])): w.writerow(r)
    with open(path(y, m), "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=9, mtime=0) as f:
        f.write(buf.getvalue().encode("utf-8"))      # mtime=0：同樣資料壓出來的檔案位元組相同，避免無意義的 git 變更


def is_security(code):
    """股票、ETF、特別股、TDR：4 碼數字、00 開頭的 ETF、4 碼數字＋1 個英文字（特別股，如 2881A）。
    排除：權證（03～08、7 開頭的 6 碼，含 72001P 這種英文字尾的認售／牛熊證）、ETN（02 開頭）。
    2027-01-01 修正：舊規則把 7xxxxP 權證當成特別股放進來，上櫃檔數虛增到 3,000 多檔。"""
    if len(code) == 4 and code.isdigit(): return True
    if code.startswith("00"): return True
    return len(code) == 5 and code[:4].isdigit() and code[4].isalpha()


def tpex_quotes(d):
    """上櫃：先要「不含權證」版本（快很多）；拿不到再退回 fetch_tw 的全部版本再過濾"""
    import json
    try:
        j = json.loads(T.http(f"https://www.tpex.org.tw/www/zh-tw/afterTrading/dailyQuotes?date={d:%Y/%m/%d}&type=EW&response=json", "tpex").decode("utf-8"))
        O = {}
        for t in T.tables(j):
            if t.get("title") not in ("上櫃股票行情", "管理股票"): continue
            F = t["fields"]
            ic, iname, icl, ich, iop, ihi, ilo, ivol, ival = (T.idx(F, x) for x in ("代號", "名稱", "收盤", "漲跌", "開盤", "最高", "最低", "成交股數", "成交金額(元)"))
            for r in t.get("data") or []:
                O[str(r[ic]).strip()] = [str(r[iname]).strip(), T.num(r[icl]), T.num(r[ich]), T.num(r[ivol]), T.num(r[ival]), T.num(r[ihi]), T.num(r[ilo]), T.num(r[iop])]
        if O: return O
    except Exception:                                                         # noqa
        pass
    return T.tpex_quotes(d)


TPEX_OK = True     # 上櫃連續失敗就暫停上櫃（避免每天重試浪費一分鐘）
TPEX_FAIL = 0


def day_rows(d):
    """回傳這一天的列；休市回傳 None"""
    global TPEX_OK, TPEX_FAIL
    out = []
    tw = T.twse_quotes(d)
    if tw is None: return None
    for c, v in tw["L"].items():           # [名稱, 收盤, 漲跌, 成交股數, 成交金額, 最高, 最低, 開盤]
        if not is_security(c): continue
        out.append(dict(date=d.isoformat(), mkt="TWSE", code=c, name=v[0], open=v[7], high=v[5], low=v[6], close=v[1], volume=v[3], value=v[4]))
    if TPEX_OK:
        try:
            o = tpex_quotes(d)
            if not o: raise ValueError("沒有資料")
            for c, v in o.items():
                if not is_security(c): continue
                out.append(dict(date=d.isoformat(), mkt="TPEX", code=c, name=v[0], open=v[7], high=v[5], low=v[6], close=v[1], volume=v[3], value=v[4]))
            TPEX_FAIL = 0
        except Exception as e:                                                # noqa  上櫃失敗不影響上市
            TPEX_FAIL += 1; print(f"  ! {d} 上櫃失敗：{type(e).__name__}: {str(e)[:120]}")
            if TPEX_FAIL >= 5: TPEX_OK = False; print("  上櫃連續 5 天失敗，這次執行先只抓上市")
    return out


def fill(days):
    T.http.__defaults__ = (2, 45)          # 回補時最多重試 2 次，避免一天卡 1 分鐘
    by_month = {}
    for d in days: by_month.setdefault((d.year, d.month), []).append(d)
    n_new = n_closed = 0
    for (y, m), ds in sorted(by_month.items()):
        rows = load_month(y, m); changed = False
        for d in ds:
            if d.isoformat() in rows: continue
            try:
                r = day_rows(d)
            except Exception as e:                                            # noqa
                print(f"  ! {d} 失敗：{e}"); continue
            if r is None: n_closed += 1; continue
            rows[d.isoformat()] = r; changed = True; n_new += 1
            if n_new % 20 == 0: print(f"  … {d}（{len(r)} 列）", flush=True)
        if changed:
            save_month(y, m, rows)
            print(f"{y}-{m:02d}：{len(rows)} 個交易日、{sum(len(v) for v in rows.values())} 列", flush=True)
    print(f"新增 {n_new} 天，休市 {n_closed} 天")


def weekdays(a, b):
    d = a
    while d <= b:
        if d.weekday() < 5: yield d
        d += dt.timedelta(days=1)


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "daily"
    today = T.today()
    if cmd == "daily":
        fill([d for d in weekdays(today - dt.timedelta(days=8), today)][-5:])
    elif cmd == "year":
        y = int(argv[2]); fill(list(weekdays(dt.date(y, 1, 1), min(dt.date(y, 12, 31), today))))
    elif cmd == "range":
        a = dt.date.fromisoformat(argv[2] + "-01"); bm = dt.date.fromisoformat(argv[3] + "-01")
        b = (bm.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
        fill(list(weekdays(a, min(b, today))))
    else:
        print(__doc__); sys.exit(1)


if __name__ == "__main__":
    main(sys.argv)
