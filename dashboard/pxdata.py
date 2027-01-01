#!/usr/bin/env python3
"""個股日資料（收盤、成交值）共用載入：給 rotation.py、stock_info.py 用。
來源（全部 raw.githubusercontent.com）：
  A. dmsoul76823-bit/tw-stock-data prices/{code}.csv：2015 起、有開盤價（只有約 125 檔）
  B. 其餘標的用「全市場每日檔」拼起來（只有收盤與成交值，沒有開盤價）：
     william7044/tw-stock-dashboard data/daily/YYYY/YYYY-MM-DD.json（上市＋上櫃，2025-09-26～2026-11-04，之後停更）
     weo001/gushi store/tw/days/YYYY-MM-DD.json（上市＋上櫃，2026-11-05 起每天）
回傳 {code: [(date, open 或 None, close, 成交值元)]}，日期遞增。"""
import csv, io, json, urllib.request, datetime as dt
from concurrent.futures import ThreadPoolExecutor

RAW = "https://raw.githubusercontent.com/"
SRC_A = RAW + "dmsoul76823-bit/tw-stock-data/main/data/prices/{c}.csv"
SRC_W = RAW + "william7044/tw-stock-dashboard/main/data/daily/{y}/{d}.json"
SRC_G = RAW + "weo001/gushi/main/store/tw/days/{d}.json"
W_FROM, W_TO = dt.date(2025, 9, 26), dt.date(2026, 11, 4)


def _get(u, timeout=40):
    return urllib.request.urlopen(u, timeout=timeout).read()


def _num(x):
    try:
        v = float(x)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def load_a(code):
    out, last = [], None
    for r in csv.DictReader(io.StringIO(_get(SRC_A.format(c=code)).decode("utf-8"))):
        cl = _num(r.get("close")) or last
        if not cl:
            continue
        out.append((r["date"], _num(r.get("open")) or cl, cl, (_num(r.get("volume")) or 0) * cl))
        last = cl
    return out


def _weekdays(a, b):
    d = a
    while d <= b:
        if d.weekday() < 5:
            yield d
        d += dt.timedelta(days=1)


def load_market(codes, today=None):
    """全市場每日檔 → {code: {date: (close, value)}}；讀不到的日子（休市）略過。"""
    today = today or dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    codes = set(codes)

    def one(job):
        kind, d = job
        try:
            j = json.loads(_get((SRC_W if kind == "w" else SRC_G).format(y=d.year, d=d.isoformat())).decode("utf-8"))
        except Exception:  # noqa  404＝休市或沒有檔
            return d.isoformat(), None
        rows = {}
        if kind == "w":
            for mk in ("twse", "tpex"):
                for c, v in (((j.get(mk) or {}).get("quotes") or {}).get("rows") or {}).items():
                    if c in codes and v and _num(v[0]):
                        rows[c] = (float(v[0]), (float(v[3]) if len(v) > 3 and v[3] else 0) * 1e6)
        else:
            for mk in ("L", "O"):
                for c, v in (j.get(mk) or {}).items():
                    if c in codes and len(v) > 4 and _num(v[1]):
                        rows[c] = (float(v[1]), float(v[4] or 0))
        return d.isoformat(), rows
    jobs = [("w", d) for d in _weekdays(W_FROM, min(W_TO, today))] + [("g", d) for d in _weekdays(W_TO + dt.timedelta(days=1), today)]
    out = {c: {} for c in codes}
    with ThreadPoolExecutor(16) as ex:
        for d, rows in ex.map(one, jobs):
            for c, v in (rows or {}).items():
                out[c][d] = v
    return out


def load_all(codes, today=None):
    """先試 A（有開盤、歷史長）；沒有的用 B。回傳 (資料, 用 B 的代號集合)。"""
    codes = list(codes)

    def fa(c):
        try:
            return c, load_a(c)
        except Exception:  # noqa
            return c, None
    with ThreadPoolExecutor(12) as ex:
        res = dict(ex.map(fa, codes))
    miss = [c for c in codes if not res.get(c)]
    if miss:
        mk = load_market(miss, today)
        for c in miss:
            res[c] = [(d, None, v[0], v[1]) for d, v in sorted(mk[c].items())]
    return res, set(miss)
