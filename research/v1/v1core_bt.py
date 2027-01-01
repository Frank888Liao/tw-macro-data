#!/usr/bin/env python3
"""v1 用「共用核心」回測（2027-01-01，GPT 第二輪 P1-01／P1-02）
  - 帳戶規則：core/v1acct.py（和每日紙上交易同一份程式，等價測試見 core/tests）
  - 訊號：dashboard/strategy.py 的 signals()（含 P/C 加碼；P/C 有資料的日子才會加碼）
  - 行情：PROXY_TX＝大台 TX 近月真實價格 × 每點 10 元（代理行情，不是真實微台）
P/C 資料：data/fut/chips_daily.csv（2026-07 起）＋環境變數 V1_PCR 指定的 pcr_hist.csv（2025-03 起，在 Project）。
用法：V1_RAW=<期交所日資料資料夾> python3 v1core_bt.py"""
import os, sys, csv
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "core"), os.path.join(ROOT, "dashboard")]
import fut, v1r as V, v1acct as A, strategy as S


def load_pcr():
    p = {}
    f = os.environ.get("V1_PCR") or os.path.join(ROOT, "data", "fut", "pcr_daily.csv")   # 2027-01-01 起 repo 內建（2025-03 起）
    if f and os.path.exists(f):
        for r in csv.DictReader(open(f, encoding="utf-8")):
            p[r["date"]] = float(r["pcr_oi"])
    f = os.path.join(ROOT, "data", "fut", "chips_daily.csv")
    if os.path.exists(f):
        for r in csv.DictReader(open(f, encoding="utf-8-sig")):
            try: p[r["日期"]] = float(r["PC未平倉比(%)"])
            except (KeyError, ValueError): pass
    return p


PCR = load_pcr()
LEV, WHY, _ = S.signals(V.C, [PCR.get(d) for d in V.DAYS])


def bars(a, b, lev=None):
    """a～b 期間的 PROXY_TX bars；L＝前一交易日收盤決定的槓桿"""
    lev = lev or LEV
    out, held = [], None
    for i in range(1, V.N):
        d, pd = V.DAYS[i], V.DAYS[i - 1]
        if d < a or d > b: continue
        bs = V.P[(d, "day")]; h = fut.held(d, bs)
        if h is None: continue
        pb = V.P.get((pd, "day"), {})
        roll = held is not None and held != h
        held = h
        if h not in pb: continue
        o, hi, lo, c = bs[h]
        out.append({"date": d, "pc": pb[h][3], "o": o, "h": hi, "l": lo, "c": c, "roll": roll, "L": lev[i - 1], "why": WHY[i - 1]})
    return out


def stats(eq, cap):
    v = [e[1] for e in eq]; yrs = len(v) / 245
    cagr = (v[-1] / cap) ** (1 / yrs) - 1 if v[-1] > 0 else -1
    pk, mdd = cap, 0.0
    for x in v: pk = max(pk, x); mdd = min(mdd, x / pk - 1)
    return cagr, mdd


if __name__ == "__main__":
    print("P/C 有資料的天數", sum(1 for d in V.DAYS if d in PCR), "；P/C 加碼天數", sum(1 for w in WHY if w == "main_boost"))
    for name, lev in (("v1（含 P/C，有資料時）", LEV), ("v1＋緩衝 2%（不含 P/C）", V.signals(bout=2)), ("v1（不含 P/C，對照）", V.signals())):
        row = []
        for a, b in (V.P1, V.P2):
            r = A.run(bars(a, b, lev), cap=200_000, kind="PROXY_TX", why_text=S.WHY_TEXT)
            c, m = stats(r["equity"], 200_000); row.append(f"{c*100:5.1f}%／{m*100:4.0f}%")
        print(f"{name:24s} 2004–2014 {row[0]}   2015–2026 {row[1]}   （{A.KINDS['PROXY_TX']}）")
