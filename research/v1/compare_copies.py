#!/usr/bin/env python3
"""v1 帳戶計算副本對照（2027-01-01，GPT 第三輪 P1-4：改接核心前先新舊並跑）
同一份代理行情（大台 TX × 10 元）、同一份訊號，分別用：
  舊：dashboard/txbt.py run_f()（v1_hist.py 歷史快照、stress.py 壓力測試用的那份）
  新：core/v1acct.py run()（和每日紙上交易等價）
列出兩者差異，並逐條用「把新核心的某條規則關掉」來解釋差異來自哪裡。
用法：V1_RAW=<期交所日資料> python3 compare_copies.py"""
import os, sys, types
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "core"), os.path.join(ROOT, "dashboard")]
sys.modules.setdefault("lab3", types.ModuleType("lab3"))     # txbt 只有 main() 用到 lab3，run_f 用不到
import v1core_bt as VB, v1acct as A, txbt


def old(bars, cap=200_000):
    f = [{"date": b["date"], "o": b["o"], "h": b["h"], "l": b["l"], "c": b["c"], "pc": b["pc"], "roll": b["roll"]} for b in bars]
    sig = [b["L"] for b in bars[1:]] + [0.0]      # run_f：第 t 列用 sig[t-1]
    f = [{"date": "", "o": 1, "h": 1, "l": 1, "c": 1, "pc": 1, "roll": False}] + f
    sig = [bars[0]["L"]] + sig
    eq, rolls, rc = txbt.run_f(f, sig, 1, len(f), cap=cap, lock=0.5)
    return [(d, v) for d, v in eq]


def stats(eq, cap=200_000):
    v = [x[1] for x in eq]; yrs = len(v) / 245
    c = (v[-1] / cap) ** (1 / yrs) - 1 if v[-1] > 0 else -1
    pk, m = cap, 0
    for x in v: pk = max(pk, x); m = min(m, x / pk - 1)
    return c, m


if __name__ == "__main__":
    for a, b in (("2004-07-01", "2014-12-31"), ("2015-01-01", "2026-12-31")):
        bs = VB.bars(a, b)
        o = old(bs)
        n = A.run(bs, cap=200_000, kind="PROXY_TX")
        n_eq = [(e[0], e[1]) for e in n["equity"]]
        diff_days = sum(1 for x, y in zip(o, n_eq) if abs(x[1] - y[1]) > 1)
        first = next(((x[0], x[1], y[1]) for x, y in zip(o, n_eq) if abs(x[1] - y[1]) > 1), None)
        co, mo = stats(o); cn, mn = stats(n_eq)
        # 解釋：關掉新核心的 40% 減碼（risk_cut=0）→ 應該更接近舊版
        n2 = A.run(bs, cap=200_000, kind="PROXY_TX", risk_cut=0.0)
        c2, m2 = stats([(e[0], e[1]) for e in n2["equity"]])
        cuts = sum(1 for t in n["trades"] if "40%" in t["note"]); liq = sum(1 for t in n["trades"] if t["act"] == "斷頭")
        print(f"{a[:4]}–{b[:4]}：舊 run_f {co*100:5.1f}%／{mo*100:4.0f}%   新核心 {cn*100:5.1f}%／{mn*100:4.0f}%   "
              f"新核心關掉 40% 減碼 {c2*100:5.1f}%／{m2*100:4.0f}%")
        print(f"   不同的天數 {diff_days}／{len(o)}；第一次不同：{first}；新核心 40% 減碼 {cuts} 次、斷頭 {liq} 次")
