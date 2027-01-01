#!/usr/bin/env python3
"""v1 改良研究（2026-12-30）：用期交所真實台指期近月價格（含轉倉）回測 v1 與各種變化。
訊號：加權指數收盤（和 v1 一樣）；成交：隔天日盤開盤（或夜盤開盤變化）；成本：單邊 17 元＋期交稅＋滑價 1 點（每口微台）。
口數用小數（看策略本身好壞，不受 20 萬口數取整影響）；獲利保留照 v1（交易帳戶翻倍時一半移到預備金）。
P/C 加碼：雲端只有 2025-03 以後的 P/C，所以所有版本都「不含 P/C 加碼」，只比相對好壞。
兩段：2004-07～2014-12、2015-01～2026-12。
"""
import csv, math, sys, json, os
import fut

RAW = os.environ.get("V1_RAW", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "fut", "raw_daily"))   # 期交所日資料（2027-01-01 起放在 repo：data/fut/raw_daily，2004-01～2026-12）
P = fut.load(RAW)
IDX = {r["Date"]: float(r["Close"]) for r in csv.DictReader(open(os.environ.get("V1_TAIEX", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "tw", "taiex.csv"))))}
DAYS = sorted(d for d, s in P if s == "day" and d in IDX)
N = len(DAYS)
C = [IDX[d] for d in DAYS]
PV, FEE, TAX, SLIP = 10, 17, 0.00002, 1


def sma(x, n):
    o, s = [None] * len(x), 0.0
    for i, v in enumerate(x):
        s += v
        if i >= n: s -= x[i - n]
        if i >= n - 1: o[i] = s / n
    return o


MA = {n: sma(C, n) for n in (20, 60, 90, 120, 240)}


def signals(ma=60, lev=3, bout=0.0, dip=True, ladder=None, ens=None):
    """回傳每天收盤決定的目標槓桿。ladder＝(低倍, 高倍, 長均線)：季線上且長均線上用高倍、只在季線上用低倍。
    ens＝[均線…]：槓桿＝lev × 站上的均線比例。"""
    m, m20 = MA[ma], MA[20]
    L = [0.0] * N
    inT = False; dipon = False; ent = 0; days = 0
    for i in range(N):
        if m[i] is None or (ladder and MA[ladder[2]][i] is None) or (ens and any(MA[k][i] is None for k in ens)): continue
        c = C[i]
        if not inT and c > m[i]: inT = True
        elif inT and c <= m[i] * (1 - bout / 100): inT = False
        if inT:
            dipon = False
            if ladder: L[i] = ladder[1] if c > MA[ladder[2]][i] else ladder[0]
            elif ens: L[i] = lev * sum(c > MA[k][i] for k in ens) / len(ens)
            else: L[i] = lev
            continue
        if ens:
            f = sum(c > MA[k][i] for k in ens) / len(ens)
            if f > 0 and not dipon: L[i] = lev * f * 0.5      # 季線下但其他均線之上：半倉
        if dipon:
            days += 1
            if c > m20[i] or days >= 20 or c < ent * 0.92: dipon = False
            else: L[i] = max(L[i], 2); continue
            continue
        if dip and i > 0 and c / C[i - 1] - 1 <= -0.04:
            dipon, ent, days = True, c, 0; L[i] = max(L[i], 2)
    return L


def run(L, a, b, night=False, lock=0.5, cap=1e7):
    """a,b＝起訖日期。night=True：訊號在日盤收盤後，夜盤開盤（15:00）就成交（2017-05 起才有夜盤）。"""
    E, R, base, n, held = cap, 0.0, cap, 0.0, None
    eq, trades = [], 0
    peak = cap; mdd = 0
    prev_c = None
    for i in range(1, N):
        d, pd = DAYS[i], DAYS[i - 1]
        if d < a or d > b: continue
        bars = P[(d, "day")]
        h = fut.held(d, bars)
        if h is None: continue
        pb = P.get((pd, "day"), {})
        # 轉倉：前一天收盤從舊合約換到新合約（扣成本），用新合約前一日收盤當基準
        if held != h:
            if held is not None and n:
                trades += 2 * abs(n)
                E -= 2 * abs(n) * (FEE + SLIP * PV + (pb.get(h, pb.get(held, (0, 0, 0, 0)))[3]) * PV * TAX)
            held = h
        if h not in pb:
            continue
        pc = pb[h][3]
        o, hi, lo, c = bars[h]
        tgt_prev = L[i - 1]
        use_n = night
        if use_n:
            nb = P.get((d, "night"), {})          # 這個 date 的夜盤＝前一天 15:00 開始
            if h in nb:
                no = nb[h][0]
                E += n * PV * (no - pc)            # 昨收 → 夜盤開（舊部位）
                if lock and E >= 2 * base:
                    mv = (E - base) * lock; E -= mv; R += mv; base = E
                want = tgt_prev * E / (no * PV)
                if abs(want - n) > 1e-9:
                    trades += abs(want - n); E -= abs(want - n) * (FEE + SLIP * PV + no * PV * TAX); n = want
                E += n * PV * (c - no)             # 夜盤開 → 今天日盤收
            else:
                use_n = False
        if not use_n:
            E += n * PV * (o - pc)
            if lock and E >= 2 * base:
                mv = (E - base) * lock; E -= mv; R += mv; base = E
            want = tgt_prev * E / (o * PV)
            if abs(want - n) > 1e-9:
                trades += abs(want - n); E -= abs(want - n) * (FEE + SLIP * PV + o * PV * TAX); n = want
            E += n * PV * (c - o)
        tot = E + R
        eq.append((d, tot)); peak = max(peak, tot); mdd = min(mdd, tot / peak - 1)
        if E <= 0: break
    yrs = len(eq) / 245
    cagr = (eq[-1][1] / cap) ** (1 / yrs) - 1 if eq and eq[-1][1] > 0 else -1
    return {"cagr": cagr, "mdd": mdd, "end": eq[-1][1] / cap if eq else 0, "eq": eq}


P1, P2, P3 = ("2004-07-01", "2014-12-31"), ("2015-01-01", "2026-12-31"), ("2017-06-01", "2026-12-31")


def line(name, L, night=False, per=(P1, P2)):
    rs = [run(L, a, b, night=night) for a, b in per]
    print(f"{name:34}" + "  ".join(f"{r['cagr'] * 100:6.1f}%/{r['mdd'] * 100:5.0f}%" for r in rs))
    return rs


if __name__ == "__main__":
    print(f"資料 {DAYS[0]}～{DAYS[-1]}，{N} 天（真實台指期近月、含轉倉；不含 P/C 加碼）")
    print(f"{'版本':34}{'2004/7–2014':>16}{'2015–2026':>16}")
    base = line("v1（不含 P/C）", signals())
    print("--- 出場緩衝（跌破季線 x% 才出）")
    for b in (1, 2, 3): line(f"緩衝 {b}%", signals(bout=b))
    print("--- 倍數（凱利觀點）")
    for lv in (2, 2.5, 3.5, 4, 5): line(f"主策略 {lv} 倍", signals(lev=lv))
    print("--- 趨勢強弱分級（季線上：長均線也站上用高倍，否則低倍）")
    for lo, hi, lm in ((2, 4, 240), (3, 4, 240), (2, 4, 120), (3, 4, 120)): line(f"{lo}／{hi} 倍（{lm} 日線）", signals(ladder=(lo, hi, lm)))
    print("--- 多條均線投票（槓桿＝3 倍 × 站上比例）")
    line("20/60/120/240 投票", signals(ens=[20, 60, 120, 240]))
    line("60/120/240 投票", signals(ens=[60, 120, 240]))
    print("--- 組合")
    line("緩衝 2% ＋ 2／4 倍（240 日線）", signals(bout=2, ladder=(2, 4, 240)))
    line("緩衝 2% ＋ 3／4 倍（240 日線）", signals(bout=2, ladder=(3, 4, 240)))
    print("--- 成交時點（2017-06～2026，只有這段有夜盤）")
    line("v1 隔天日盤開盤成交", signals(), per=(P3,))
    line("v1 當晚夜盤開盤就成交", signals(), night=True, per=(P3,))
    line("緩衝 2% 隔天日盤開盤", signals(bout=2), per=(P3,))
    line("緩衝 2% 當晚夜盤開盤", signals(bout=2), night=True, per=(P3,))
