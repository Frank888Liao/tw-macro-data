#!/usr/bin/env python3
"""「只有最新一期」資料的永久存檔＋國際長期序列（2027-01-01，資料庫擴充計畫第 4、8 項等）

官方很多資料只提供「現在」的版本，不存就沒有歷史。這支程式每天把它們存下來：
  data/archive/company/YYYY-MM.csv.gz    上市＋上櫃公司基本資料快照（每月一份；上市日期、產業、股本…→ 重建「當時有哪些公司」）
  data/archive/industry/YYYY-MM.json     產業分類快照（每月一份；追蹤產業變化）
  data/archive/ann/YYYY-MM.json          重大訊息永久保存（data/tw/ann.json 只留 10 天）{發言日: {代號: [主旨…]}}
  data/archive/revenue_first_seen.csv    月營收「第一次在資料裡出現」的日期：code,year,month,first_seen
                                          （官方彙總表沒有申報日；從今天起累積真實的可得日期）
  data/macro/fred/{序列}.csv             FRED 完整歷史（fetch_macro.py 只抓 2010／2019 起；這裡抓全部）
用法：python scripts/fetch_archive.py [daily|fred]（daily＝前四項；fred＝完整序列，每週一次即可）"""
import csv, datetime as dt, gzip, io, json, os, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__)); DATA = os.path.join(HERE, "..", "data")
A = os.path.join(DATA, "archive")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
TZ = dt.timezone(dt.timedelta(hours=8))
FRED_IDS = ["DFEDTARU", "DFEDTARL", "DFF", "DGS10", "DGS2", "DGS3MO", "T10Y2Y", "T10Y3M", "VIXCLS", "BAMLH0A0HYM2", "BAA10Y",
            "DTWEXBGS", "DCOILWTICO", "NFCI", "DEXTAUS", "DEXJPUS", "DFII10", "WALCL", "CPIAUCSL", "CPILFESL", "PCEPILFE",
            "PPIFIS", "PAYEMS", "UNRATE", "ICSA", "RSAFS", "A191RL1Q225SBEA", "SP500", "NASDAQCOM", "DJIA"]   # 黃金 GOLDAMGBD228NLBM 已被 FRED 下架（404）


UA_FRED = {"User-Agent": "Mozilla/5.0 (tw-market-data; macro fetch)"}   # 和 fetch_macro.py 相同；假裝 Chrome 時 FRED 會一直逾時（2027-01-01 實測）


def http(u, timeout=45, tries=2, headers=None):
    err = None
    for k in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=headers or UA), timeout=timeout).read()
        except Exception as e: err = e; time.sleep(5 * (k + 1))                    # noqa
    raise RuntimeError(f"{u}：{err}")


def gz_write(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=9, mtime=0) as f: f.write(text.encode("utf-8"))


def company(month):
    rows, fields = [], None
    for u, mkt in (("https://openapi.twse.com.tw/v1/opendata/t187ap03_L", "TWSE"), ("https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O", "TPEX")):
        try:
            js = json.loads(http(u).decode("utf-8-sig"))
            for r in js:
                r = {"市場": mkt, **{k.strip(): (str(v).strip() if v is not None else "") for k, v in r.items()}}
                rows.append(r); fields = fields or list(r)
            print(f"公司基本資料 {mkt}：{len(js)} 家")
        except Exception as e: print(f"! 公司基本資料 {mkt}：{e}")             # noqa
    if not rows: return
    allf = list(dict.fromkeys(k for r in rows for k in r))
    buf = io.StringIO(); w = csv.DictWriter(buf, allf, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    gz_write(os.path.join(A, "company", f"{month}.csv.gz"), buf.getvalue())


def industry(month):
    src = os.path.join(DATA, "tw", "industry.json")
    if not os.path.exists(src): return
    d = json.load(open(src, encoding="utf-8")); p = os.path.join(A, "industry", f"{month}.json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    print(f"產業分類：{len(d)} 檔")


def ann():
    src = os.path.join(DATA, "tw", "ann.json")
    if not os.path.exists(src): return
    d = json.load(open(src, encoding="utf-8")); n = 0
    for day, items in d.items():
        p = os.path.join(A, "ann", f"{day[:7]}.json"); os.makedirs(os.path.dirname(p), exist_ok=True)
        cur = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
        old = cur.get(day, {})
        for code, subj in items.items():
            merged = list(dict.fromkeys((old.get(code) or []) + list(subj)))
            if merged != old.get(code): n += 1
            old[code] = merged
        cur[day] = old
        json.dump(cur, open(p, "w", encoding="utf-8"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    print(f"重大訊息：更新 {n} 檔次")


def revenue_first_seen(today):
    p = os.path.join(A, "revenue_first_seen.csv"); seen = {}
    if os.path.exists(p):
        for r in csv.DictReader(open(p, encoding="utf-8")): seen[(r["code"], r["year"], r["month"])] = r["first_seen"]
    folder = os.path.join(DATA, "tw", "revenue"); n = 0
    for fn in os.listdir(folder) if os.path.isdir(folder) else []:
        code = fn[:-4]
        for r in csv.DictReader(open(os.path.join(folder, fn), encoding="utf-8")):
            k = (code, r["revenue_year"], r["revenue_month"])
            if k not in seen:
                # 第一次執行：已經有的歷史資料標成 "before-2027-01-01"（不知道真正公告日）；之後新出現的才記今天
                seen[k] = today if os.path.exists(p) else "before-" + today; n += 1
    os.makedirs(A, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["code", "year", "month", "first_seen"])
        for k in sorted(seen): w.writerow([*k, seen[k]])
    print(f"營收 first_seen：新增 {n} 筆（共 {len(seen)}）")


def fred():
    """FRED 完整歷史：一次要全部會逾時（2027-01-01 實測），改成每 10 年一段分批抓再接起來"""
    out = os.path.join(DATA, "macro", "fred"); os.makedirs(out, exist_ok=True); ok = 0
    this_year = dt.date.today().year
    for sid in FRED_IDS:
        rows = {}; head = None; bad = 0
        for y0 in range(1950, this_year + 1, 10):
            u = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={y0}-01-01&coed={min(y0 + 9, this_year)}-12-31"
            try:
                t = http(u, timeout=60, headers=UA_FRED).decode("utf-8-sig").strip().splitlines()
                head = head or t[0]
                for line in t[1:]:
                    d, _, v = line.partition(",")
                    if v not in ("", "."): rows[d] = v
            except Exception as e:                                            # noqa
                bad += 1; print(f"  ! {sid} {y0}s：{type(e).__name__} {str(e)[-60:]}")
            time.sleep(0.5)
        if rows and bad == 0:
            with open(os.path.join(out, f"{sid}.csv"), "w", encoding="utf-8") as f:
                f.write((head or f"observation_date,{sid}") + "\n" + "\n".join(f"{d},{rows[d]}" for d in sorted(rows)) + "\n")
            ok += 1; ds = sorted(rows); print(f"FRED {sid}：{len(rows)} 筆 {ds[0]}～{ds[-1]}", flush=True)
        else:
            print(f"! FRED {sid}：{'部分時段失敗，不存（避免半套資料）' if rows else '沒有資料'}", flush=True)
    print(f"FRED 完整序列 {ok}/{len(FRED_IDS)}")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "daily"
    now = dt.datetime.now(TZ); today = now.date().isoformat(); month = today[:7]
    jobs = ([("公司基本資料", lambda: company(month)), ("產業分類", lambda: industry(month)), ("重大訊息", ann),
             ("營收 first_seen", lambda: revenue_first_seen(today))] if cmd == "daily" else []) + ([("FRED", fred)] if cmd in ("fred", "all") else [])
    for name, fn in jobs:
        try: fn()
        except Exception as e: print(f"! {name}：{e}")                            # noqa


if __name__ == "__main__":
    main(sys.argv)
