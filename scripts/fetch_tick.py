"""台指期 TX 逐筆成交 → 1 分 K（期交所「前 30 個交易日期貨每筆成交資料」，免費 CSV 版）。

期交所只保留最近 30 個交易日，所以每天抓、存成 1 分 K 才能累積歷史。
產出：data/tick/TX_1m/YYYY-MM-DD.csv（一個交易日一檔，檔名＝期交所檔案日期）
  欄位：session,dt,contract,open,high,low,close,volume
  session：day（一般時段 08:45～13:45）、night（盤後時段 15:00～隔天 05:00）
  dt：該分鐘 K 的開始時間（台北時間，YYYY-MM-DD HH:MM；夜盤過午夜用實際日期）
  contract：當時段成交量最大的單一月份 TX 合約（價差單、週契約不算），等於近月、轉倉期自動換到次月
  volume：期交所欄位「成交數量(B+S)」÷ 2＝口數
用法：python scripts/fetch_tick.py           抓頁面上全部可下載的日期（已存在的跳過）
      python scripts/fetch_tick.py 2026-12-24 只抓指定日期
"""
import csv, io, os, re, sys, time, zipfile, datetime as dt, urllib.request

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
PAGE = "https://www.taifex.com.tw/cht/3/dlFutPrevious30DaysSalesData"
FILE = "https://www.taifex.com.tw/file/taifex/Dailydownload/DailydownloadCSV/Daily_{}.zip"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "tick", "TX_1m")
TZ = dt.timezone(dt.timedelta(hours=8))


def get(url, tries=3):
    err = None
    for k in range(tries):
        try:
            b = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180).read()
            time.sleep(2)
            return b
        except Exception as e:  # noqa
            err = e; time.sleep(10 * (k + 1))
    raise err


def dates_available():
    """從下載頁抓檔名；抓不到就猜最近 45 天的平日。"""
    try:
        html = get(PAGE).decode("utf-8", "replace")
        ds = sorted(set(re.findall(r"DailydownloadCSV/Daily_(\d{4}_\d{2}_\d{2})\.zip", html)))
        if ds:
            return [d.replace("_", "-") for d in ds]
        print("! 下載頁找不到 CSV 檔名，改用猜的日期")
    except Exception as e:  # noqa
        print("! 下載頁讀不到：", e)
    today = dt.datetime.now(TZ).date()
    return [(today - dt.timedelta(days=k)).isoformat() for k in range(45, -1, -1) if (today - dt.timedelta(days=k)).weekday() < 6]


def parse(raw, fdate):
    """回傳 1 分 K 列。raw＝zip 內 CSV 位元組。"""
    txt = raw.decode("cp950", "replace")
    rows = csv.reader(io.StringIO(txt))
    head = next(rows, None)
    bars = {}       # (session, contract) -> {minute: [o,h,l,c,v]}
    vol = {}        # (session, contract) -> 量
    for r in rows:
        if len(r) < 6:
            continue
        prod = r[1].strip()
        if prod != "TX":
            continue
        ct = r[2].strip()
        if "/" in ct or not re.fullmatch(r"\d{6}", ct):     # 價差單、週契約
            continue
        d, t = r[0].strip(), r[3].strip().zfill(6)
        try:
            px, q = float(r[4]), float(r[5]) / 2
        except ValueError:
            continue
        hh = int(t[:2])
        sess = "day" if 8 <= hh < 14 else "night"
        day = dt.datetime.strptime(d, "%Y%m%d").date()
        mkey = f"{day.isoformat()} {t[:2]}:{t[2:4]}"
        k = (sess, ct)
        b = bars.setdefault(k, {})
        x = b.get(mkey)
        if x is None:
            b[mkey] = [px, px, px, px, q]
        else:
            x[1] = max(x[1], px); x[2] = min(x[2], px); x[3] = px; x[4] += q
        vol[k] = vol.get(k, 0) + q
    out = []
    for sess in ("night", "day"):
        cands = [(v, ct) for (s, ct), v in vol.items() if s == sess]
        if not cands:
            continue
        ct = max(cands)[1]
        for m in sorted(bars[(sess, ct)]):
            o, h, l, c, v = bars[(sess, ct)][m]
            out.append([sess, m, ct, o, h, l, c, int(v)])
    return out


def one(d):
    path = os.path.join(OUT, d + ".csv")
    if os.path.exists(path):
        return "已存在"
    try:
        z = zipfile.ZipFile(io.BytesIO(get(FILE.format(d.replace("-", "_")))))
    except Exception as e:  # noqa
        return f"下載失敗（{str(e)[:60]}）"
    names = [n for n in z.namelist() if n.lower().endswith(".csv")]
    if not names:
        return "zip 裡沒有 CSV"
    rows = parse(z.read(names[0]), d)
    if not rows:
        return "沒有 TX 成交"
    os.makedirs(OUT, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["session", "dt", "contract", "open", "high", "low", "close", "volume"])
        w.writerows(rows)
    n = {s: sum(1 for r in rows if r[0] == s) for s in ("day", "night")}
    return f"日盤 {n['day']} 根、夜盤 {n['night']} 根（{rows[-1][2]}）"


if __name__ == "__main__":
    ds = sys.argv[1:] or dates_available()
    print("要抓", len(ds), "天：", ds[0], "～", ds[-1])
    for d in ds:
        print(d, one(d))
