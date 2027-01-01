#!/usr/bin/env python3
"""v1 壓力測試：新核心 vs 舊 run_f 並跑（2027-01-01）
方法和 dashboard/stress.py 相同：把真實日資料（加權指數報酬、大台 TX 近月開高低收相對前收、轉倉、P/C）切成 60 日區塊，
隨機接成 15 年的假想行情，在每條路徑上跑 v1。差別：
  - 行情改用 research/v1 的大台 TX 日資料（代理行情），不需要另外的 fut_tx.csv
  - 同一條路徑同時用舊 txbt.run_f 與新 core/v1acct.run 計算，比較達標機率、回撤、存活
  - 新核心多兩個結果：交易帳戶回撤與總資產回撤分開、預備金三種模式
⚠️ 單一策略（只有 v1）、單一帳戶；「同一份 20 萬＋多策略」的達標模擬要等共同資金中心完成。結果只是研究紀錄，不放首頁。
用法：V1_RAW=<期交所日資料> python3 stress_core.py [路徑數，預設 1000]"""
import os, sys, random, json, types
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "core"), os.path.join(ROOT, "dashboard")]
sys.modules.setdefault("lab3", types.ModuleType("lab3"))
import v1core_bt as VB, v1r as V, v1acct as A, strategy as S, txbt

BLOCK, YEARS, WARM, CAP, TARGET = 60, 15, 300, 200_000, 20_000_000
IDX = dict(zip(V.DAYS, V.C))


def records():
    bs = VB.bars("2004-07-01", "2026-12-31")
    recs, prev = [], None
    for b in bs:
        if prev is not None and b["date"] in IDX and prev["date"] in IDX:
            recs.append((IDX[b["date"]] / IDX[prev["date"]], b["o"] / b["pc"], b["h"] / b["pc"], b["l"] / b["pc"], b["c"] / b["pc"], b["roll"], VB.PCR.get(b["date"])))
        prev = b
    return recs


def path_bars(path, level=40000.0):
    close, fc, bars = [level], level, []
    for k, (ri, o, h, l, c, roll, p) in enumerate(path):
        close.append(close[-1] * ri); pc = fc
        bars.append({"date": f"P{k:05d}", "pc": pc, "o": pc * o, "h": pc * h, "l": pc * l, "c": pc * c, "roll": roll})
        fc = pc * c
    lev, why, _ = S.signals(close[1:], [p for *_, p in path])
    for k in range(1, len(bars)): bars[k]["L"] = lev[k - 1]; bars[k]["why"] = why[k - 1]
    bars[0]["L"] = 0.0
    return bars[WARM:]


def run_old(bars):
    f = [{"date": "", "o": 1, "h": 1, "l": 1, "c": 1, "pc": 1, "roll": False}] + bars
    sig = [b["L"] for b in bars[1:]] + [0.0]; sig = [bars[0]["L"]] + sig
    eq, _, _ = txbt.run_f(f, sig, 1, len(f), cap=CAP, lock=S.LOCK)
    v = [x[1] for x in eq]
    return v + [v[-1]] * (len(bars) - len(v))


def run_new(bars, mode="refill"):
    r = A.run(bars, cap=CAP, kind="PROXY_TX", reserve_mode=mode, check=False)
    v = [e[1] for e in r["equity"]]
    return v + [max(v[-1], 0)] * (len(bars) - len(v)), r


def summarize(paths):
    N = len(paths); out = {}
    for y in (5, 10, 15):
        k = min(y * 245 - 1, len(paths[0]) - 1)
        vals = sorted(p[k] / CAP for p in paths)
        out[f"{y}年"] = {"中位數倍數": round(vals[N // 2], 1), "最差5%": round(vals[int(N * .05)], 2), "最好5%": round(vals[int(N * .95)], 1),
                        "達標2000萬": round(sum(1 for p in paths if max(p[:k + 1]) >= TARGET) / N, 3), "虧損機率": round(sum(1 for v in vals if v < 1) / N, 3)}
    mdd = []
    for p in paths:
        pk, m = CAP, 0
        for v in p: pk = max(pk, v); m = min(m, v / pk - 1 if pk > 0 else 0)
        mdd.append(m)
    mdd.sort()
    out["最大回撤"] = {"中位數": round(mdd[N // 2], 3), "最差10%": round(mdd[int(N * .1)], 3), "超過60%機率": round(sum(1 for x in mdd if x < -.6) / N, 3)}
    out["跌破4萬機率"] = round(sum(1 for p in paths if min(p) < 0.2 * CAP) / N, 3)
    return out


if __name__ == "__main__":
    n_paths = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    recs = records(); rng = random.Random(20261107); days = WARM + YEARS * 245
    old_p, new_p, lock_p, comp_p, events = [], [], [], [], {"減碼": 0, "斷頭": 0, "補回": 0}
    for _ in range(n_paths):
        path = []
        while len(path) < days:
            s = rng.randrange(0, len(recs) - BLOCK); path.extend(recs[s:s + BLOCK])
        bars = path_bars(path[:days])
        old_p.append(run_old(bars))
        v, r = run_new(bars); new_p.append(v)
        for t in r["trades"]:
            events["減碼"] += "40%" in t["note"]; events["斷頭"] += t["act"] == "斷頭"; events["補回"] += t["act"] == "預備金補回"
        lock_p.append(run_new(bars, "locked")[0]); comp_p.append(run_new(bars, "compound")[0])
    res = {"路徑數": n_paths, "區塊": BLOCK, "年數": YEARS, "行情": A.KINDS["PROXY_TX"],
           "舊 run_f（目前看板的壓力測試規則）": summarize(old_p), "新核心（有限補回，＝每日紙上規則）": summarize(new_p),
           "新核心（永久鎖定預備金）": summarize(lock_p), "新核心（全額複投）": summarize(comp_p), "新核心觸發次數（全部路徑合計）": events}
    json.dump(res, open(os.path.join(ROOT, "results", "v1_stress_core_2027-01-01.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))
