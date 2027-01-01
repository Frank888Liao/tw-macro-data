#!/usr/bin/env python3
"""歷史財報彙總（公開資訊觀測站「彙總報表」，2027-01-01 資料庫擴充第三批）

每一季抓上市（sii）＋上櫃（otc）全體公司的：
  income ＝綜合損益表（t163sb04）：營業收入、營業毛利、營業利益、本期淨利、基本每股盈餘…
  balance＝資產負債表（t163sb05）：資產總計、負債總計、權益總計、每股淨值…
官方彙總表依產業別分成好幾張表（一般業、金融業、保險業…），欄位不同，所以存成「長格式」：
產出：data/fin/{income|balance}/YYYYQn.csv.gz   欄位：year,season,mkt,code,name,table,field,value
  table＝第幾張表（同一季同一種報表裡的順序）；field＝官方欄位名稱原文；value＝數字（仟元，EPS 為元）
用途：毛利率＝營業毛利÷營業收入；ROE＝本期淨利÷權益；EPS 成長…（研究時一律用「法定公告期限」當作知道的日期：
      Q1→5/15、Q2→8/14、Q3→11/14、Q4（年報）→隔年 3/31，避免偷看）
用法：
  python scripts/fetch_fin.py season 2024 3          抓一季
  python scripts/fetch_fin.py range 2013 1 2026 3    回補（已有的季跳過）
  python scripts/fetch_fin.py latest                 最近兩季（排程用，會覆蓋更新）"""
import csv, datetime as dt, gzip, html, io, os, re, sys, time, urllib.parse, urllib.request
from html.parser import HTMLParser

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "fin")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
      "Content-Type": "application/x-www-form-urlencoded"}
URL = "https://mopsov.twse.com.tw/mops/web/ajax_{}"
KIND = {"income": "t163sb04", "balance": "t163sb05"}
H = ["year", "season", "mkt", "code", "name", "table", "field", "value"]
GAP = 6.0


class Tables(HTMLParser):
    """把 HTML 裡每一張 <table> 轉成 [[儲存格文字…]…]"""
    def __init__(self):
        super().__init__(); self.tables = []; self.row = None; self.cell = None; self.depth = 0
    def handle_starttag(self, tag, a):
        if tag == "table": self.depth += 1; self.tables.append([])
        elif tag == "tr" and self.depth: self.row = []
        elif tag in ("td", "th") and self.row is not None: self.cell = []
    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(re.sub(r"\s+", " ", "".join(self.cell)).strip()); self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.row and self.tables: self.tables[-1].append(self.row)
            self.row = None
        elif tag == "table": self.depth -= 1
    def handle_data(self, d):
        if self.cell is not None: self.cell.append(d)


def num(s):
    s = str(s).replace(",", "").strip()
    if s in ("", "--", "-", "N/A"): return None
    try: return float(s)
    except ValueError: return None


def fetch(kind, mkt, y, s):
    form = dict(encodeURIComponent=1, step=1, firstin=1, off=1, isQuery="Y", TYPEK=mkt, year=y - 1911, season=f"{s:02d}")
    req = urllib.request.Request(URL.format(KIND[kind]), data=urllib.parse.urlencode(form).encode(), headers=UA)
    err = None
    for k in range(3):
        try:
            b = urllib.request.urlopen(req, timeout=120).read()
            t = b.decode("utf-8", errors="replace")
            if "查詢過於頻繁" in t or "Overrun" in t:
                err = "查詢過於頻繁"; time.sleep(30 * (k + 1)); continue
            return t
        except Exception as e:                                                # noqa
            err = e; time.sleep(10 * (k + 1))
    raise RuntimeError(f"{kind} {mkt} {y}Q{s}：{err}")


def parse(t, y, s, mkt):
    p = Tables(); p.feed(t); out = []; ti = 0
    for tb in p.tables:
        if len(tb) < 2: continue
        head = tb[0]
        if not head or "公司代號" not in head[0]: continue
        ti += 1
        for r in tb[1:]:
            if len(r) != len(head) or not re.match(r"^\w{4,6}$", r[0]): continue
            for f, v in zip(head[2:], r[2:]):
                x = num(v)
                if x is not None: out.append([y, s, mkt, r[0], r[1], ti, html.unescape(f), x])
    return out


def save(kind, y, s, rows):
    d = os.path.join(ROOT, kind); os.makedirs(d, exist_ok=True)
    buf = io.StringIO(); w = csv.writer(buf); w.writerow(H); w.writerows(sorted(rows, key=lambda r: (r[2], r[3], r[5], r[6])))
    with open(os.path.join(d, f"{y}Q{s}.csv.gz"), "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=9, mtime=0) as f:
        f.write(buf.getvalue().encode("utf-8"))


def season(y, s, overwrite=False):
    for kind in KIND:
        p = os.path.join(ROOT, kind, f"{y}Q{s}.csv.gz")
        if os.path.exists(p) and not overwrite: continue
        rows = []
        for mkt in ("sii", "otc"):
            try:
                t = fetch(kind, mkt, y, s); r = parse(t, y, s, mkt); rows += r
                print(f"  {kind} {mkt} {y}Q{s}：{len({x[3] for x in r})} 家、{len(r)} 筆", flush=True)
                if not r: print("    （沒有資料；回應開頭：", re.sub(r"\s+", " ", t[:200]), "）")
            except Exception as e:                                            # noqa
                print(f"  ! {e}")
            time.sleep(GAP)
        if rows: save(kind, y, s, rows)


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "latest"
    if cmd == "season":
        season(int(argv[2]), int(argv[3]), overwrite=True)
    elif cmd == "range":
        y, s, y1, s1 = map(int, argv[2:6])
        while (y, s) <= (y1, s1):
            season(y, s); s += 1
            if s > 4: y, s = y + 1, 1
    elif cmd == "latest":
        t = dt.date.today(); q = (t.month - 1) // 3           # 本季還沒公布 → 抓前兩季
        cands = [(t.year, q), (t.year, q - 1)] if q >= 2 else ([(t.year, 1), (t.year - 1, 4)] if q == 1 else [(t.year - 1, 4), (t.year - 1, 3)])
        for y, s in cands: season(y, s, overwrite=True)
    else:
        print(__doc__); sys.exit(1)


if __name__ == "__main__":
    main(sys.argv)
