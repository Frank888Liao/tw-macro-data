#!/usr/bin/env python3
"""公司行動與籌碼分散（官方免費來源；2027-01-01，資料庫擴充計畫第一批）

產出（data/corp/）：
  delisted_twse.csv      終止上市公司：date,code,name（證交所「終止上市公司」清單，每次整份重抓）
  exdiv_twse.csv         上市除權除息計算結果：date,code,name,close_before,ref_price,value,kind,limit_up,limit_down,open_ref,ex_div_ref
                         （證交所 TWT49U，民國 92 年 5 月起；用來還原權息）
  tdcc/YYYY-MM-DD.csv    集保戶股權分散表（全市場，每週一份；集保開放資料只保留最新一週 → 必須每週存，否則永久缺）
                         欄位照集保原檔：資料日期,證券代號,持股分級,人數,股數,占集保庫存數比例%

用法：
  python scripts/fetch_corp.py delisted
  python scripts/fetch_corp.py exdiv [YYYY-MM-DD 起] [YYYY-MM-DD 迄]   預設最近 10 天；回補：exdiv 2003-05-01 2026-12-31（按月）
  python scripts/fetch_corp.py tdcc
  python scripts/fetch_corp.py daily                                  delisted＋最近 10 天除權息＋tdcc（已有的週次跳過）
失敗時印出原因並保留舊檔，不會把既有資料清掉。"""
import csv, datetime as dt, io, json, os, re, sys, time, urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "corp")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
TZ = dt.timezone(dt.timedelta(hours=8))
GAP = 3.0


def http(url, tries=3, timeout=60):
    err = None
    for k in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except Exception as e:                                                # noqa
            err = e; time.sleep(5 * (k + 1))
    raise RuntimeError(f"{url}：{err}")


def dec(b):
    for enc in ("utf-8-sig", "cp950", "big5"):
        try: return b.decode(enc)
        except UnicodeDecodeError: pass
    return b.decode("utf-8", errors="replace")


def roc(s):
    """民國 115年09月01日 / 115/09/01 / 1150901 → 2026-09-01"""
    d = re.findall(r"\d+", str(s))
    if len(d) >= 3: y, m, dd = int(d[0]), int(d[1]), int(d[2])
    elif len(d) == 1 and len(d[0]) == 7: y, m, dd = int(d[0][:3]), int(d[0][3:5]), int(d[0][5:])
    else: return None
    return f"{y + 1911 if y < 1911 else y:04d}-{m:02d}-{dd:02d}"


def num(s):
    try: return float(str(s).replace(",", "").strip())
    except ValueError: return None


def delisted():
    txt = dec(http("https://www.twse.com.tw/company/suspendListingCsvAndHtml?type=csv&lang=zh"))
    rows = []
    for r in csv.reader(io.StringIO(txt)):
        if len(r) >= 3 and roc(r[0]) and re.match(r"^\w{4,6}$", r[2].strip()):
            rows.append([roc(r[0]), r[2].strip(), r[1].strip()])
    if len(rows) < 50:
        print(f"終止上市清單只有 {len(rows)} 筆，格式可能改變，保留舊檔"); return
    os.makedirs(ROOT, exist_ok=True)
    with open(os.path.join(ROOT, "delisted_twse.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["date", "code", "name"]); w.writerows(sorted(rows))
    print(f"終止上市 {len(rows)} 家（{min(r[0] for r in rows)}～{max(r[0] for r in rows)}）")


EX_H = ["date", "code", "name", "close_before", "ref_price", "value", "kind", "limit_up", "limit_down", "open_ref", "ex_div_ref"]


def exdiv(a, b):
    path = os.path.join(ROOT, "exdiv_twse.csv"); os.makedirs(ROOT, exist_ok=True)
    old = {}
    if os.path.exists(path):
        for r in csv.DictReader(open(path, encoding="utf-8")): old[(r["date"], r["code"])] = r
    d = a.replace(day=1); n_new = 0
    while d <= b:
        e = min((d.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1), b)
        s = max(d, a)
        urls = [f"https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate={s:%Y%m%d}&endDate={e:%Y%m%d}&response=json",
                f"https://www.twse.com.tw/exchangeReport/TWT49U?response=json&strDate={s:%Y%m%d}&endDate={e:%Y%m%d}"]
        got = None
        for url in urls:
            try:
                j = json.loads(dec(http(url)))
            except Exception as ex:                                           # noqa
                print(f"  ! {url[:60]}… 失敗：{ex}"); continue
            data = j.get("data") or next((t.get("data") for t in (j.get("tables") or []) if t.get("data")), None)
            if data:
                got = data; break
            print(f"  （{s:%Y-%m} {url.split('/')[3]} 沒有資料：stat={j.get('stat')!r} keys={list(j)[:8]}）")
            time.sleep(GAP)
        for r in got or []:
            date = roc(r[0]); code = str(r[1]).strip()
            if not date: continue
            rec = dict(zip(EX_H, [date, code, str(r[2]).strip(), num(r[3]), num(r[4]), num(r[5]), str(r[6]).strip(),
                                  num(r[7]), num(r[8]), num(r[9]), num(r[10])]))
            if (date, code) not in old: n_new += 1
            old[(date, code)] = rec
        print(f"  除權息 {s:%Y-%m}：{len(got or [])} 筆")
        time.sleep(GAP)
        d = e + dt.timedelta(days=1)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, EX_H); w.writeheader()
        for k in sorted(old): w.writerow(old[k])
    print(f"除權息：共 {len(old)} 筆，新增 {n_new}")


def tdcc():
    txt = dec(http("https://opendata.tdcc.com.tw/getOD.ashx?id=1-5", timeout=120))
    lines = txt.strip().splitlines()
    if len(lines) < 1000:
        print(f"集保股權分散只有 {len(lines)} 行，格式可能改變，不存"); return
    first = next(csv.reader([lines[1]]))
    date = roc(first[0]) or (first[0][:4] + "-" + first[0][4:6] + "-" + first[0][6:8] if re.match(r"^\d{8}$", first[0]) else None)
    if not date:
        print("集保股權分散：讀不出資料日期，不存", first[:3]); return
    out = os.path.join(ROOT, "tdcc"); os.makedirs(out, exist_ok=True)
    p = os.path.join(out, f"{date}.csv")
    if os.path.exists(p):
        print(f"集保股權分散 {date} 已有"); return
    open(p, "w", encoding="utf-8").write(txt)
    print(f"集保股權分散 {date}：{len(lines) - 1} 列")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "daily"
    today = dt.datetime.now(TZ).date()
    jobs = []
    if cmd in ("delisted", "daily"): jobs.append(("終止上市", delisted))
    if cmd in ("exdiv", "daily"):
        a = dt.date.fromisoformat(argv[2]) if cmd == "exdiv" and len(argv) > 2 else today - dt.timedelta(days=10)
        b = dt.date.fromisoformat(argv[3]) if cmd == "exdiv" and len(argv) > 3 else today
        jobs.append(("除權息", lambda: exdiv(a, b)))
    if cmd in ("tdcc", "daily"): jobs.append(("集保", tdcc))
    bad = 0
    for name, fn in jobs:
        try: fn()
        except Exception as e:                                                # noqa
            bad += 1; print(f"! {name} 失敗：{e}")
        time.sleep(GAP)
    if bad == len(jobs): sys.exit(1)


if __name__ == "__main__":
    main(sys.argv)
