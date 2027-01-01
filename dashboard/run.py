#!/usr/bin/env python3
"""用「自己的 GitHub 資料優先、別人的備援」執行看板程式。
用法：python3 run.py backtest.py out     （其他程式同理：python3 run.py 程式.py 參數…）

做法：執行前把 urllib.request.urlopen 換掉。程式讀到下表的外部網址時，先讀使用者自己的 repo
（Frank888Liao/tw-macro-data，GitHub Actions 每天從證交所／櫃買中心／期交所官方網站抓）：
  自己的資料「夠新、夠長」→ 用自己的；不夠 → 讀原本的外部網址，兩邊比較後用日期較新的。
自己的 repo 讀不到（404、斷線）→ 直接用外部網址，行為和以前完全一樣。
原本的程式碼不用改；每次執行結束會印出各來源實際用了哪一邊，並寫到 out/sources_used.json。
"""
import csv, io, json, os, re, runpy, sys, time, datetime as dt, urllib.request

OWN = "https://raw.githubusercontent.com/Frank888Liao/tw-macro-data/main/data/"
GH = r"https://raw\.githubusercontent\.com/"
TZ = dt.timezone(dt.timedelta(hours=8))
FRESH_DAYS = 4          # 自己的資料最後一天距今 ≤ 4 天才算「夠新」（週末＋一天假日）

# (外部網址的正規表示式, 自己的網址, 檢查方式, 最少筆數)
#   csv   ：第一欄是日期，看最後一列的日期與列數（csv_lower：同上，另把自己檔案的表頭轉小寫）
#   json  ：看 JSON 裡的日期欄位（market.json 的 date、whole.json 的 raw.日期）
#   flows ：voidful 的法人檔，看最後一列的日期
#   exists：只要讀得到就用自己的（每日檔、重大訊息）
#   margin：Andrew 的 raw.json（融資金額清單）→ 由自己的 margin.csv 轉成同樣格式
RULES = [
    (GH + r"yopoyuan-star/Z-score/main/data/taiex\.csv$", OWN + "tw/taiex.csv", "csv", 500),
    (GH + r"dmsoul76823-bit/tw-stock-data/main/data/prices/TAIEX\.csv$", OWN + "tw/taiex.csv", "csv_lower", 500),   # dmsoul 的表頭是小寫
    (GH + r"dmsoul76823-bit/tw-stock-data/main/data/prices/(\w+)\.csv$", OWN + "tw/prices/{0}.csv", "csv", 250),
    (GH + r"dmsoul76823-bit/tw-stock-data/main/data/revenue/(\w+)\.csv$", OWN + "tw/revenue/{0}.csv", "csv", 13),
    (GH + r"dmsoul76823-bit/tw-stock-data/main/data/latest\.csv$", OWN + "tw/latest.csv", "csv2", 20),
    (GH + r"optoptoptopt/taiwan-futures-daily/main/data/(chips_daily|basis_daily)\.csv$", OWN + "fut/{0}.csv", "csv", 60),
    (GH + r"Andrew810523/taifex-data/main/data/latest\.json$", OWN + "tw/whole.json", "json", 0),
    (GH + r"Andrew810523/taifex-data/main/data/raw\.json$", OWN + "tw/margin.csv", "margin", 20),
    (GH + r"weo001/gushi/main/data/market\.json$", OWN + "tw/market.json", "json", 0),
    (GH + r"weo001/gushi/main/store/tw/days/(\d{4}-\d\d-\d\d)\.json$", OWN + "tw/days/{0}.json", "exists", 0),
    (GH + r"weo001/gushi/main/store/tw/ann\.json$", OWN + "tw/ann.json", "exists", 0),
    (GH + r"voidful/tw-institutional-stocker/main/data/twse_flows\.csv$", OWN + "insti/twse_flows.csv", "flows", 0),
]

_orig = urllib.request.urlopen
USED = {}           # 外部網址（去掉代號）→ {"own": n, "ext": n, "why": …}


class Resp:
    def __init__(self, b, url):
        self._b, self.url, self.status = io.BytesIO(b), url, 200
        self.headers = {}

    def read(self, *a):
        return self._b.read(*a)

    def close(self):
        pass

    def getcode(self):
        return 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _fetch(u, timeout):
    return _orig(u, timeout=timeout).read()


def today():
    return dt.datetime.now(TZ).date()


def _csv_info(b, col=0):
    """回傳 (最後一列日期, 資料列數)。"""
    t = b.decode("utf-8-sig", "replace").strip().splitlines()
    rows = [l for l in t[1:] if l.strip()]
    if not rows:
        return None, 0
    last = next(csv.reader([rows[-1]]))
    d = last[col].strip()[:10] if len(last) > col else None
    return (d if re.match(r"^\d{4}-\d\d-\d\d$", d or "") else None), len(rows)


def _json_date(b):
    try:
        j = json.loads(b.decode("utf-8"))
    except Exception:  # noqa
        return None
    if isinstance(j, dict):
        return str(j.get("date") or (j.get("raw") or {}).get("日期") or "")[:10] or None
    return None


def _fresh(d):
    try:
        return (today() - dt.date.fromisoformat(d)).days <= FRESH_DAYS
    except Exception:  # noqa
        return False


def _margin_to_raw(b):
    """自己的 margin.csv（date,amount_k,lots,short,value_k,ratio）→ Andrew raw.json 的格式（只放用得到的欄位）。"""
    out = []
    for r in csv.DictReader(io.StringIO(b.decode("utf-8-sig"))):
        try:
            out.append({"日期": r["date"], "融資金額": float(r["amount_k"]), "融券": float(r["short"] or 0)})
        except (KeyError, ValueError):
            pass
    return json.dumps(out, ensure_ascii=False).encode("utf-8")


def _note(key, side, why=""):
    x = USED.setdefault(key, {"own": 0, "ext": 0, "why": {}})
    x[side] += 1
    if why:
        x["why"][why] = x["why"].get(why, 0) + 1


def route(url, timeout):
    for pat, own_t, kind, mn in RULES:
        m = re.match(pat, url)
        if not m:
            continue
        key = re.sub(r"\(.*?\)", "*", pat.replace(GH, "")).replace("\\", "")
        own_url = own_t.format(*m.groups())
        try:
            ob = _fetch(own_url, timeout)
        except Exception as e:  # noqa  自己的沒有這個檔 → 用外部
            _note(key, "ext", "自己的沒有" if "404" in str(e) else "自己的讀取失敗")
            return None
        if kind == "exists":
            _note(key, "own"); return ob
        if kind == "margin":
            d, n = _csv_info(ob)
            if d and n >= mn and _fresh(d):
                _note(key, "own"); return _margin_to_raw(ob)
            _note(key, "ext", "自己的不夠新"); return None
        if kind == "flows":          # 外部檔很大（17MB），只在自己的不夠新時才讀
            od, _ = _csv_info(ob)
            if od and _fresh(od):
                _note(key, "own"); return ob
            _note(key, "ext", "自己的不夠新"); return None
        # csv / csv2 / json：兩邊都讀，用最後日期較新的；同一天用自己的（自己的筆數太少時除外）
        if kind == "csv_lower":          # 自己的 taiex.csv 表頭是 Date,Open…；dmsoul 的 TAIEX.csv 是 date,open…
            t = ob.decode("utf-8-sig")
            nl = t.find("\n")
            ob = (t[:nl].lower() + t[nl:]).encode("utf-8") if nl > 0 else ob
        col = 1 if kind == "csv2" else 0
        info = (lambda b: (_json_date(b), 1)) if kind == "json" else (lambda b: _csv_info(b, col))
        od, on = info(ob)
        try:
            eb = _fetch(url, timeout)
            ed, en = info(eb)
        except Exception:  # noqa  外部讀不到（404、斷線）
            eb, ed, en = None, None, 0
        own_len_ok = on >= mn or (ed is not None and on >= en)     # 外部讀不到時，自己的必須達到最少筆數
        if od and own_len_ok and (not ed or od >= ed):
            _note(key, "own", "" if not ed or od == ed else "比外部新"); return ob
        if ed:
            _note(key, "ext", "外部日期較新" if od and ed > od else "自己的筆數不夠" if od else "自己的格式不對"); return eb
        if od and on >= min(mn, 60):     # 外部沒有這個檔（例如新上市股票）：自己的有 60 筆以上就用
            _note(key, "own", "外部讀不到"); return ob
        _note(key, "ext", "兩邊都不夠"); return None       # 交回原程式（多半會 404，原程式有自己的備援）
    return None


def urlopen(u, *a, **k):
    url = u.full_url if isinstance(u, urllib.request.Request) else str(u)
    timeout = k.get("timeout") or (a[1] if len(a) > 1 else 60)
    if url.startswith("https://raw.githubusercontent.com/"):
        b = route(url, timeout)
        if b is not None:
            return Resp(b, url)
    return _orig(u, *a, **k)


def prepare(here):
    """融資維持率的長期歷史：自己的 margin.csv → margin_hist.csv（stock_info.py 讀；專案裡已有就不動）。"""
    p = os.path.join(here, "margin_hist.csv")
    if os.path.exists(p) and not os.path.exists(p + ".auto"):
        return
    try:
        b = _fetch(OWN + "tw/margin.csv", 60)
        rows = list(csv.DictReader(io.StringIO(b.decode("utf-8-sig"))))
        if len(rows) < 250:
            return
        with open(p, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["date", "amount_yi", "ratio"])
            for r in rows:
                w.writerow([r["date"], round(float(r["amount_k"]) / 1e5, 1), r["ratio"]])
        open(p + ".auto", "w").write("由 run.py 從 tw-macro-data/data/tw/margin.csv 產生\n")
    except Exception as e:  # noqa
        print("! margin_hist 準備失敗：", e)


def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    script = sys.argv[1]
    here = os.path.dirname(os.path.abspath(script))
    sys.path.insert(0, here)
    prepare(here)
    urllib.request.urlopen = urlopen
    sys.argv = sys.argv[1:]
    out = next((x for x in sys.argv[1:] if not x.endswith(".py")), "out")
    t0 = time.time()
    try:
        runpy.run_path(script, run_name="__main__")
    finally:
        rep = {k: v for k, v in sorted(USED.items())}
        print(f"[run.py] {os.path.basename(script)} {time.time() - t0:.0f} 秒；資料來源：" +
              "；".join(f"{k.split('/main/')[0]} 自己 {v['own']}／外部 {v['ext']}" + (f"（{', '.join(f'{a} {b}' for a, b in v['why'].items())}）" if v["why"] else "")
                       for k, v in rep.items()) if rep else f"[run.py] {os.path.basename(script)} 沒有讀外部資料")
        try:
            os.makedirs(out, exist_ok=True)
            p = os.path.join(out, "sources_used.json")
            allr = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
            allr[os.path.basename(script)] = rep
            json.dump(allr, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        except Exception:  # noqa
            pass


if __name__ == "__main__":
    main()
