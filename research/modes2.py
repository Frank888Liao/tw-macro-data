#!/usr/bin/env python3
"""同一份 20 萬的資金模式 v2（2027-01-01，GPT 第三輪：D 改成真正整數口、統一估值時間）
  A：20 萬只做台指期 v1（core/v1acct.py，代理行情 TX×10）
  B：20 萬只做個股期「2根漲停＋營收 2 檔」（research/sf run_lots，取整後合併曝險 ≤ 1.0 倍）
  C：固定拆分、兩戶各自複利、錢不互相支援
  D：每月最後一個交易日收盤「統一估值」→ 總資產依比例重新分配 → 下個月兩戶各自用分到的實際資金算整數口
     （台指期帶著原本口數接續、個股期帶著原本持股接續，不會被迫平倉再買回；資金移轉本身不算交易成本）
共同設定：台指期一律「全額複投」（不鎖利），讓比較只反映資金模式；鎖利另見 research/v1/stress_core.py。
績效以「每月底收盤」的總資產計算（月底估值；日內回撤會更深，之後補日頻）。
成交容量：這一版還沒限制（見 capacity.py），所以個股期在資金變大後的數字偏高。
用法：V1_RAW=<期交所日資料> SF_DATA=<data/tw> python3 modes2.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(HERE, "v1"), os.path.join(HERE, "sf"), os.path.join(ROOT, "core"), os.path.join(ROOT, "dashboard")]
import numpy as np
import v1core_bt as VB, v1acct as A
import sfeng as E, space as SP, ideas as ID

D0, D1, CAP = "2016-01-04", "2026-12-31", 200_000
CAP_PCT = None      # 成交容量上限（現股成交量代理），capacity.py 會設定
PER = {"2016–2020": ("2016-01", "2020-12"), "2021–2024": ("2021-01", "2024-12"), "2025 起（已看過）": ("2025-01", "2026-12")}
SF_CFG = dict(fam="event", sig="limitup_2", rk="mom120", ex="tr15", stop=0, tp=0, n=2, mkt="none", topk=150, wt="eq", frev=0.0)
S = E.prep(E.load(), 150); SP.init(S); W_SF = SP.build(SF_CFG); PRIO = SP.prio_of(SF_CFG)
DATES = S["dates"]; CF = S["Cf"]
BARS = VB.bars(D0, D1)
MONTHS = sorted({d[:7] for d in DATES if D0 <= d <= D1})


def v1_month(m, cap, lots):
    bs = [b for b in BARS if b["date"][:7] == m]
    if not bs or cap <= 0: return cap, lots
    r = A.run(bs, cap=cap, kind="PROXY_TX", reserve_mode="compound", start_lots=lots, check=False)
    return r["equity"][-1][1], r["now"]["lots"]


def sf_month(m, cap, pos, cash):
    idx = [i for i, d in enumerate(DATES) if d[:7] == m]
    if not idx or idx[0] == 0 or cap <= 0: return cap, pos, cash
    r = E.run_lots(S, W_SF, cap=cap, d0=DATES[idx[0] - 1], d1=DATES[idx[-1]], prio=PRIO,
                   start_pos=pos, start_cash=cash if pos is not None else cap, cap_pct=CAP_PCT)
    pos, cash = r["pos"], r["cash"]
    close_val = cash + float(np.nansum(pos * np.nan_to_num(CF[idx[-1]])))     # 月底「收盤」估值（統一估值時間）
    return close_val, pos, cash


def simulate(w, rebalance):
    """w＝台指期比例；rebalance=True 為 D、False 為 C（w=1 → A、w=0 → B）"""
    a_eq, a_lots = CAP * w, 0
    b_eq, b_pos, b_cash = CAP * (1 - w), None, None
    out = []
    for m in MONTHS:
        if w > 0: a_eq, a_lots = v1_month(m, a_eq, a_lots)
        if w < 1:
            b_eq, b_pos, b_cash = sf_month(m, b_eq, b_pos, b_cash)
        tot = (a_eq if w > 0 else 0) + (b_eq if w < 1 else 0)
        out.append((m, tot))
        if rebalance and 0 < w < 1 and tot > 0:          # 月底收盤後重新分配：台指期權益直接調整；個股期調整現金
            tgt_a = tot * w; tgt_b = tot - tgt_a
            b_cash += tgt_b - b_eq; b_eq = tgt_b; a_eq = tgt_a
    return out


def metrics(series):
    res = {}; v = np.array([CAP] + [x[1] for x in series], float); ms = [None] + [x[0] for x in series]
    for k, (a, b) in PER.items():
        idx = [i for i, m in enumerate(ms) if m and a <= m <= b]
        e = v[idx[0] - 1:idx[-1] + 1]; yrs = (len(e) - 1) / 12
        res[k] = ((e[-1] / e[0]) ** (1 / yrs) - 1 if e[-1] > 0 and e[0] > 0 else -1, float((e / np.maximum.accumulate(e) - 1).min()))
    yrs = (len(v) - 1) / 12
    res["全期"] = ((v[-1] / v[0]) ** (1 / yrs) - 1 if v[-1] > 0 else -1, float((v / np.maximum.accumulate(v) - 1).min()))
    res["期末"] = v[-1]
    return res


if __name__ == "__main__":
    rows = {"A 只做台指期": simulate(1.0, False), "B 只做個股期": simulate(0.0, False)}
    for w in (0.5, 0.7, 0.3):
        rows[f"C 固定 {int(w*100)}/{int(100-w*100)}"] = simulate(w, False)
        rows[f"D 每月再平衡 {int(w*100)}/{int(100-w*100)}（整數口）"] = simulate(w, True)
    out = {}
    cols = list(PER) + ["全期"]
    print(f"{'模式':30s}" + "".join(f"{c:>18s}" for c in cols) + "      期末")
    for k, s in rows.items():
        m = metrics(s); out[k] = {c: [round(m[c][0], 4), round(m[c][1], 4)] for c in cols} | {"end": round(m["期末"])}
        print(f"{k:30s}" + "".join(f"  {m[c][0]*100:6.1f}%／{m[c][1]*100:4.0f}%" for c in cols) + f"   {m['期末']:>13,.0f}")
    json.dump(out, open(os.path.join(ROOT, "results", "modes2_2027-01-01.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
