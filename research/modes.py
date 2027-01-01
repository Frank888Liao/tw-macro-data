#!/usr/bin/env python3
"""同一份 20 萬的資金模式比較（2027-01-01，GPT 第二輪 P0-02）
  A：20 萬只做台指期 v1（共用核心 core/v1acct.py，代理行情 TX×10）
  B：20 萬只做個股期「2根漲停＋營收 2 檔」（research/sf 整數口 run_lots）
  C：固定拆分，兩個帳戶各自獨立、錢不互相支援（50/50、70/30、30/70）
  D：同 C，但每月第一個交易日把兩戶拉回目標比例（近似：用各自 10 萬規模的日報酬再平衡，
     忽略再平衡後口數取整的差異；真正的「共同資金中心逐筆批准」要等統一核心完成後再做）
合併績效一律 = 同一份 20 萬，不會有兩個 20 萬。
注意：台指期權益是「收盤」估值、個股期整數口是「開盤」估值，同一天合併有半天的時間差。
用法：V1_RAW=<期交所日資料> SF_DATA=<data/tw> python3 modes.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(HERE, "v1"), os.path.join(HERE, "sf"), os.path.join(ROOT, "core"), os.path.join(ROOT, "dashboard")]
import numpy as np
import v1core_bt as VB, v1acct as A, strategy as St
import sfeng as E, space as SP, ideas as ID

D0, D1 = "2016-01-04", "2026-12-31"
PER = {"2016–2020": ("2016-01-01", "2020-12-31"), "2021–2024": ("2021-01-01", "2024-12-31"), "2025 起（已看過）": ("2025-01-01", "2026-12-31")}
SF_CFG = dict(fam="event", sig="limitup_2", rk="mom120", ex="tr15", stop=0, tp=0, n=2, mkt="none", topk=150, wt="eq", frev=0.0)

S = E.prep(E.load(), 150); SP.init(S); W_SF = SP.build(SF_CFG)


def v1_series(cap):
    r = A.run(VB.bars(D0, D1), cap=cap, kind="PROXY_TX", why_text=St.WHY_TEXT)
    return {e[0]: e[1] for e in r["equity"]}


def sf_series(cap):
    r = E.run_lots(S, W_SF, cap=cap, d0=D0, d1=D1)
    return dict(zip(r["ds"], r["eq"])), r["fill"]


def align(*ser):
    days = sorted(set().union(*[s.keys() for s in ser]))
    out, last = [], [None] * len(ser)
    for d in days:
        for k, s in enumerate(ser):
            if d in s: last[k] = s[d]
        if all(x is not None for x in last): out.append((d, list(last)))
    return out


def metrics(pairs):
    """pairs＝[(日期, 總資產)]；各期間年化與最大回撤（期間起點用前一個估值點）"""
    res = {}
    ds = [p[0] for p in pairs]; v = np.array([p[1] for p in pairs], float)
    for k, (a, b) in PER.items():
        idx = [i for i, d in enumerate(ds) if a <= d <= b]
        if len(idx) < 30: continue
        e = v[max(idx[0] - 1, 0):idx[-1] + 1]; yrs = (len(e) - 1) / 245
        cagr = (e[-1] / e[0]) ** (1 / yrs) - 1 if e[-1] > 0 and e[0] > 0 else -1
        mdd = float((e / np.maximum.accumulate(e) - 1).min())
        res[k] = (cagr, mdd)
    yrs = (len(v) - 1) / 245
    res["全期"] = ((v[-1] / v[0]) ** (1 / yrs) - 1 if v[-1] > 0 else -1, float((v / np.maximum.accumulate(v) - 1).min()))
    res["期末"] = v[-1]
    return res


def rebalance(pairs, w):
    """pairs 為兩戶各自的權益；每月第一天拉回目標比例 w（台指期比例）。回傳 [(日期, 總資產)]"""
    tot, out, cur_m = 200_000.0, [], None
    a_amt, b_amt = tot * w, tot * (1 - w)
    prev = None
    for d, (va, vb) in pairs:
        if prev:
            ra = va / prev[0] - 1 if prev[0] > 0 else 0; rb = vb / prev[1] - 1 if prev[1] > 0 else 0
            a_amt *= 1 + ra; b_amt *= 1 + rb
        if d[:7] != cur_m:
            cur_m = d[:7]; t = a_amt + b_amt; a_amt, b_amt = t * w, t * (1 - w)
        out.append((d, a_amt + b_amt)); prev = (va, vb)
    return out


if __name__ == "__main__":
    rows = {}
    a = v1_series(200_000); rows["A 只做台指期 v1（20 萬）"] = metrics(sorted(a.items()))
    b, fill = sf_series(200_000); rows[f"B 只做個股期 2根漲停（20 萬，買到 {fill*100:.0f}%）"] = metrics(sorted(b.items()))
    for w in (0.5, 0.7, 0.3):
        ca, cb = int(200_000 * w), int(200_000 * (1 - w))
        sa = v1_series(ca); sb, fb = sf_series(cb)
        pairs = align(sa, sb)
        rows[f"C 固定 {int(w*100)}/{int((1-w)*100)}（台指 {ca//10000} 萬＋個股 {cb//10000} 萬，個股買到 {fb*100:.0f}%）"] = metrics([(d, x + y) for d, (x, y) in pairs])
        sa10 = v1_series(100_000); sb10, _ = sf_series(100_000)
        rows[f"D 每月再平衡 {int(w*100)}/{int((1-w)*100)}（近似）"] = metrics(rebalance(align(sa10, sb10), w))
    out = {}
    print(f"{'模式':52s} " + " ".join(f"{k:>16s}" for k in list(PER) + ["全期"]) + "   期末")
    for k, m in rows.items():
        print(f"{k:52s} " + " ".join(f"{m[p][0]*100:6.1f}%／{m[p][1]*100:4.0f}%" if p in m else " " * 16 for p in list(PER) + ["全期"]) + f"   {m['期末']:,.0f}")
        out[k] = {p: [round(m[p][0], 4), round(m[p][1], 4)] for p in list(PER) + ["全期"] if p in m} | {"end": round(m["期末"])}
    json.dump(out, open(os.path.join(ROOT, "results", "modes_2027-01-01.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
