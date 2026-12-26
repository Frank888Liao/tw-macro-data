"""台指期 TX 日 K（期交所「期貨每日交易行情」futDataDown，免費）：一般時段與盤後時段分開。

產出：data/fut/tx_daily.csv
  欄位：date,session,contract,open,high,low,close,volume,settle,oi
  date＝期交所的「交易日期」；session＝day（一般）／night（盤後，2017-05-15 起）
  contract＝該日該時段成交量最大的單一月份合約（價差單、週契約不算）＝近月，轉倉期自動換月
用法：python scripts/fetch_futdaily.py                最近 2 個月（排程用）
      python scripts/fetch_futdaily.py 2004-01 2026-12  依月份回補
"""
import csv, io, os, re, sys, time, datetime as dt, urllib.request, urllib.parse

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
URL = "https://www.taifex.com.tw/cht/3/futDataDown"
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "fut", "tx_daily.csv")
H = ["date", "session", "contract", "open", "high", "low", "close", "volume", "settle", "oi"]
TZ = dt.timezone(dt.timedelta(hours=8))


def post(a, b):
    form = urllib.parse.urlencode({"down_type": "1", "commodity_id": "TX", "commodity_id2": "",
                                   "queryStartDate": a.strftime("%Y/%m/%d"), "queryEndDate": b.strftime("%Y/%m/%d")}).encode()
    err = None
    for k in range(3):
        try:
            raw = urllib.request.urlopen(urllib.request.Request(URL, data=form, headers=UA), timeout=120).read()
            time.sleep(2)
            txt = raw.decode("cp950", "replace")
            if txt.lstrip().lower().startswith(("<!doctype", "<html")):
                print("  ! 回傳網頁而不是 CSV", a); return []
            return [[c.strip() for c in r] for r in csv.reader(io.StringIO(txt)) if r]
        except Exception as e:  # noqa
            err = e; time.sleep(10 * (k + 1))
    raise err


def num(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return None


def month(ym):
    y, m = map(int, ym.split("-"))
    return dt.date(y, m, 1)


def main(a, b):
    old = {}
    if os.path.exists(PATH):
        for r in csv.DictReader(open(PATH, encoding="utf-8")):
            old[(r["date"], r["session"])] = r
    d = a
    n_new = 0
    while d <= b:
        nxt = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        rows = post(d, nxt - dt.timedelta(days=1))
        if not rows:
            d = nxt; continue
        head = rows[0]
        ix = {h: i for i, h in enumerate(head)}
        def col(r, *names):
            for nm in names:
                for h, i in ix.items():
                    if nm in h and i < len(r):
                        return r[i]
            return ""
        best = {}
        for r in rows[1:]:
            if col(r, "契約") != "TX":
                continue
            ct = col(r, "到期月份")
            if not re.fullmatch(r"\d{6}", ct):
                continue
            o, h_, l, c, v = (num(col(r, x)) for x in ("開盤價", "最高價", "最低價", "收盤價", "成交量"))
            if not (o and h_ and l and c):
                continue
            sess = "night" if "盤後" in col(r, "交易時段") else "day"
            y, m_, dd = col(r, "交易日期").split("/")
            date = f"{int(y):04d}-{int(m_):02d}-{int(dd):02d}"
            key = (date, sess)
            if key not in best or (v or 0) > best[key]["volume"]:
                best[key] = {"date": date, "session": sess, "contract": ct, "open": o, "high": h_, "low": l, "close": c,
                             "volume": v or 0, "settle": num(col(r, "結算價")) or "", "oi": num(col(r, "未沖銷")) or ""}
        for k, v in best.items():
            old[k] = v; n_new += 1
        print(d.strftime("%Y-%m"), len(best), "筆")
        d = nxt
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, H); w.writeheader()
        for k in sorted(old):
            w.writerow({h: old[k].get(h, "") for h in H})
    print("tx_daily.csv 共", len(old), "筆（這次更新", n_new, "）")


if __name__ == "__main__":
    if len(sys.argv) >= 3:
        main(month(sys.argv[1]), month(sys.argv[2]))
    else:
        t = dt.datetime.now(TZ).date().replace(day=1)
        main((t - dt.timedelta(days=40)).replace(day=1), t)
