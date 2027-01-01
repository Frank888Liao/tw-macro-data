#!/usr/bin/env python3
"""v1 與 v1＋緩衝 2%：20 萬、整數口、保證金上限版（2027-01-01，GPT 審查第 3 項）。
沿用 v1r.py 的真實台指期近月價格與訊號；和 v1r.run 的差別：
  - 本金 20 萬（原 1000 萬）
  - 口數無條件捨去取整數（原可買小數口）
  - 口數不超過 權益 ÷（名目 × 原始保證金比例 13.5% × 1.5 倍緩衝）
  - 仍不含 P/C 加碼；2024-07 前微台為替代行情（台指期價格 × 每點 10 元）
用法：python3 v1int.py"""
import math, fut
import v1r as V


def run_int(L, a, b, cap=2e5, mr=0.135):
    P, DAYS, N = V.P, V.DAYS, V.N
    PV, FEE, TAX, SLIP = V.PV, V.FEE, V.TAX, V.SLIP
    E, R, base, n, held = cap, 0.0, cap, 0, None
    eq, peak, mdd, lev_used = [], cap, 0, []
    for i in range(1, N):
        d, pd = DAYS[i], DAYS[i - 1]
        if d < a or d > b:
            continue
        bars = P[(d, "day")]; h = fut.held(d, bars)
        if h is None:
            continue
        pb = P.get((pd, "day"), {})
        if held != h:                     # 轉倉
            if held is not None and n:
                E -= 2 * abs(n) * (FEE + SLIP * PV + (pb.get(h, pb.get(held, (0, 0, 0, 0)))[3]) * PV * TAX)
            held = h
        if h not in pb:
            continue
        pc = pb[h][3]; o, hi, lo, c = bars[h]
        E += n * PV * (o - pc)
        if E >= 2 * base:                 # 獲利保留
            mv = (E - base) * 0.5; E -= mv; R += mv; base = E
        want = math.floor(L[i - 1] * E / (o * PV) + 1e-9)
        want = max(0, min(want, math.floor(E / (o * PV * mr * 1.5))))
        if want != n:
            E -= abs(want - n) * (FEE + SLIP * PV + o * PV * TAX); n = want
        if n:
            lev_used.append(n * o * PV / E)
        E += n * PV * (c - o)
        tot = E + R; eq.append((d, tot)); peak = max(peak, tot); mdd = min(mdd, tot / peak - 1)
        if E <= 0:
            break
    yrs = len(eq) / 245
    return dict(cagr=(eq[-1][1] / cap) ** (1 / yrs) - 1, mdd=mdd, lev=sum(lev_used) / max(len(lev_used), 1))


if __name__ == "__main__":
    for name, L in (("v1", V.signals()), ("v1＋緩衝2%", V.signals(bout=2))):
        for a, b in (V.P1, V.P2):
            f = V.run(L, a, b); g = run_int(L, a, b)
            print(f"{name:10} {a[:4]}–{b[:4]}  小數口1000萬 {f['cagr']*100:5.1f}%／{f['mdd']*100:4.0f}%   "
                  f"20萬整數口 {g['cagr']*100:5.1f}%／{g['mdd']*100:4.0f}% 平均實際槓桿 {g['lev']:.2f}")
