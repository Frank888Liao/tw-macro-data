#!/usr/bin/env python3
"""成交容量壓力測試（2027-01-01，GPT 第三輪建議 0.1%／0.5%／1%／2%；第四輪起用 modes3＋P0 修正後引擎）
每檔每天最多成交「前 20 天現股成交量中位數 × 比例」股；進場放不下一口就買不到、出場分多天賣。
⚠️ 用的是「現股」成交量（代理估算）：個股期的成交量通常遠小於現股，真實容量會更小。
要改用個股期契約歷史成交量，需下載期交所每日行情（雲端被擋，要用使用者電腦）。
用法：V1_RAW=… SF_DATA=… python3 capacity.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import modes3 as M
out = {}
cols = list(M.PER) + ["全期"]
print(f"{'情境':34s}" + "".join(f"{c:>18s}" for c in cols) + "      期末")
for pct in (None, 0.02, 0.01, 0.005, 0.001):
    M.CAP_PCT = pct
    tag = "不限容量" if pct is None else f"容量 {pct*100:g}%"
    for name, w, rb in (("B 只做個股期", 0.0, False), ("D 每月再平衡 50/50", 0.5, True)):
        m = M.metrics(M.simulate(w, rb)); k = f"{name}｜{tag}"
        out[k] = {c: [round(m[c][0], 4), round(m[c][1], 4)] for c in cols} | {"end": round(m["期末"]), "daily_mdd": round(m["每日回撤"], 4), "deferred": m["deferred"]}
        print(f"{k:34s}" + "".join(f"  {m[c][0]*100:6.1f}%／{m[c][1]*100:4.0f}%" for c in cols) + f"  日{m['每日回撤']*100:5.0f}%   {m['期末']:>13,.0f}", flush=True)
json.dump(out, open(os.path.join(M.ROOT, "results", "capacity_v3_2027-01-01.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
