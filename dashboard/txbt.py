#!/usr/bin/env python3
"""第 4 步：用台指期真實價格（近月連續、結算前一天轉倉）回測，計入轉倉成本。
訊號仍用加權指數計算（收盤算、隔天開盤用期貨成交），與加權指數代理版本比較。"""
import os, sys
import backtest as B, txdata
try:
    import lab3                                   # 只有 main() 用到
except ImportError:                               # noqa
    lab3 = None

# 2027-01-01 核心整合（GPT 第四輪開發順序第 2 步：新舊並跑）
# V1_ENGINE＝old（預設，正式行為不變）／core（改用 core/v1acct.py）／both（兩個都跑、逐日比對，差異記在 SHADOW）
ENGINE = os.environ.get("V1_ENGINE", "old")
SHADOW = []        # both 模式的比對紀錄：每次呼叫一筆 {days, diff_days, max_diff, first_diff, old_end, core_end}

FEE, TAX, SLIP, PV, IMR = B.FEE, B.TAX, B.SLIP_PTS, B.PV, B.IM_RATIO


def align(fut_path):
    d, _ = B.load()
    s = txdata.load_tx(fut_path)
    pos = {r[0]: i for i, r in enumerate(d)}
    f = [r for r in s if r["date"] in pos]
    return d, f, [pos[r["date"]] for r in f]


def run_f_old(f, sig, i0, i1, cap=B.CAP0, lock=None):
    """（舊副本）f：期貨列；sig[k]：第 k 列收盤決定的目標槓桿（k+1 列開盤執行）。"""
    E, n, R, base = float(cap), 0, 0.0, float(cap)
    eq, rolls, rollcost = [], 0, 0.0
    for t in range(i0, i1):
        r = f[t]; o, h, l, c = r["o"], r["h"], r["l"], r["c"]
        if r["roll"] and n:
            cost = abs(n) * 2 * (FEE + SLIP * PV + r["pc"] * PV * TAX)
            E -= cost; rollcost += cost; rolls += 1
        E += n * PV * (o - r["pc"])
        if lock and E >= 2 * base:
            mv = (E - base) * lock; E -= mv; R += mv; base = E
        im = o * PV * IMR
        if E < im and n == 0:
            if R > 0:                      # 交易帳戶不夠開一口：從預備金補到 2 口保證金
                mv = min(R, 2 * im - E); E += mv; R -= mv; base = E
            if E < im:
                eq.append((r["date"], E + R)); break
        L = sig[t - 1]
        # 口數四捨五入（小帳戶在高指數時，無條件捨去會長期買不到一口）；不超過保證金上限
        want = min(int(L * E / (o * PV) + 0.5), int(max(E, 0) // im))
        if want != n:
            E -= abs(want - n) * (FEE + o * PV * TAX + SLIP * PV); n = want
        if n and E + n * PV * (l - o) < 0.25 * n * l * PV * IMR:
            px = l - 2
            E += n * PV * (px - o) - n * (FEE + px * PV * TAX); n = 0   # 帳務 1.0.1：不壓到 0（欠款照算）
            eq.append((r["date"], E + R)); continue
        E += n * PV * (c - o)
        eq.append((r["date"], E + R))
    return eq, rolls, rollcost


def run_f_core(f, sig, i0, i1, cap=B.CAP0, lock=None):
    """同 run_f_old 的輸入輸出，但帳戶計算交給共用核心 core/v1acct.py。
    已知差異（都只在帳戶快倒時才會出現，歷史與 1,000 條壓力路徑上都沒有發生）：
      ①（帳務 1.0.1 起已統一：斷頭都扣手續費＋期交稅、權益不壓到 0）
      ② 舊版在「交易帳戶不夠開一口、預備金也沒了」時整段停止；核心繼續記錄（空手、權益不變），資產歸零才停止
      ③ 核心另有收盤「風險指標 < 40% 先減一口」（保命規則③，v1 照規則時從未觸發）
      ④ 核心的總資產四捨五入到元"""
    here = os.path.dirname(os.path.abspath(__file__)); core = os.path.join(os.path.dirname(here), "core")
    if core not in sys.path: sys.path.insert(0, core)
    import v1acct as A
    bars = [{"date": f[t]["date"], "pc": f[t]["pc"], "o": f[t]["o"], "h": f[t]["h"], "l": f[t]["l"], "c": f[t]["c"],
             "roll": f[t]["roll"], "L": sig[t - 1]} for t in range(i0, i1)]
    r = A.run(bars, cap=cap, kind="PROXY_TX", fee=FEE, tax=TAX, slip=SLIP, lock=(lock or 0),
              reserve_mode="refill" if lock else "compound", check=False)
    eq = [(e[0], e[1]) for e in r["equity"]]
    rolls, rc, prev = 0, 0.0, 0
    for b, e in zip(bars, r["equity"]):
        if b["roll"] and prev:
            rolls += 1; rc += prev * 2 * (FEE + SLIP * PV + b["pc"] * PV * TAX)
        prev = e[2]
    return eq, rolls, rc


def run_f(f, sig, i0, i1, cap=B.CAP0, lock=None, engine=None):
    eng = engine or ENGINE
    if eng == "old": return run_f_old(f, sig, i0, i1, cap, lock)
    if eng == "core": return run_f_core(f, sig, i0, i1, cap, lock)
    o = run_f_old(f, sig, i0, i1, cap, lock); c = run_f_core(f, sig, i0, i1, cap, lock)
    diffs = [(a[0], a[1], b[1]) for a, b in zip(o[0], c[0]) if abs(a[1] - b[1]) > 1]
    SHADOW.append({"days": len(o[0]), "core_days": len(c[0]), "diff_days": len(diffs),
                   "max_diff": max((abs(x - y) for _, x, y in diffs), default=0.0), "first_diff": diffs[0] if diffs else None,
                   "old_end": o[0][-1][1] if o[0] else None, "core_end": c[0][-1][1] if c[0] else None})
    return o                                      # both 模式仍以舊版結果為準（正式數字不變），差異只記錄


def main(fut_path):
    d, f, m = align(fut_path)
    idx = lambda s: next((k for k, r in enumerate(f) if r["date"] >= s), len(f))
    per = [("2004–2015", idx("2004-07-01"), idx("2015-07-01")), ("2015–2026", idx("2015-07-01"), len(f)),
           ("全期", idx("2004-07-01"), len(f))]
    strategies = {
        "主策略 3x（季線＋鎖利）": lab3.build(d, lambda c, i: False, 0)[0],
        "主策略＋單日跌4%搶反彈 2x": lab3.build(d, lambda c, i: i > 0 and c[i] / c[i - 1] - 1 <= -0.04, 2)[0],
        "買進持有 1x": [1.0] * len(d),
    }
    # 加權指數版本（原本的代理）
    di = lambda s: next((k for k, r in enumerate(d) if r[0] >= s), len(d))
    per_i = [(di("2004-07-01"), di("2015-07-01")), (di("2015-07-01"), len(d)), (di("2004-07-01"), len(d))]
    out = []
    for name, sig_i in strategies.items():
        sig_f = [sig_i[k] for k in m]
        lock = None if "買進持有" in name else 0.5
        line = [name]
        for (pn, a, b), (ai, bi) in zip(per, per_i):
            eq, rolls, rc = run_f(f, sig_f, a, b, lock=lock)
            sf = B.stats(eq)
            si = B.stats(B.run(d, sig_i, i0=ai, i1=bi, lock=lock)["eq"])
            line.append(f"{pn}: 指數 {si['cagr']:6.1%}/{si['mdd']:6.1%} → 期貨 {sf['cagr']:6.1%}/{sf['mdd']:6.1%}（轉倉 {rolls} 次，成本 {rc/1e4:.1f} 萬）")
            out.append({"name": name, "period": pn, "idx": si, "fut": sf, "rolls": rolls, "rollcost": round(rc)})
        print("\n".join(line))
    return out


if __name__ == "__main__":
    main(sys.argv[1])
