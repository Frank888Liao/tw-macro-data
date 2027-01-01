#!/usr/bin/env python3
"""用上傳的期交所資料（台指期＋P/C）對 v1 做完整回測，輸出統計快照 v1_static.json。"""
import sys, json, os
import backtest as B, txbt, chips, strategy as S

def main(folder, out="out"):
    d, f, m = txbt.align(folder + "/fut_tx.csv")
    pcr = chips.load_pcr(folder + "/pcr.csv")
    close = [r[4] for r in d]
    pv = [pcr.get(r[0]) for r in d]
    lev, why, _ = S.signals(close, pv)
    sf = [lev[k] for k in m]
    idx = lambda s: next((k for k, r in enumerate(f) if r["date"] >= s), len(f))
    res = {}
    for name, a, b in (("p1", idx("2004-07-01"), idx("2015-07-01")), ("p2", idx("2015-07-01"), len(f)), ("all", idx("2004-07-01"), len(f))):
        eq, rolls, rc = txbt.run_f(f, sf, a, b, lock=S.LOCK)
        bh, _, _ = txbt.run_f(f, [1.0] * len(f), a, b)
        res[name] = {"from": f[a]["date"], "to": f[b - 1]["date"], **B.stats(eq), "bh": B.stats(bh),
                     "curve": [[eq[k][0], round(eq[k][1])] for k in range(0, len(eq), 21)] + [[eq[-1][0], round(eq[-1][1])]]}
    # 最大回撤事件（全期）
    eq, _, _ = txbt.run_f(f, sf, idx("2004-07-01"), len(f), lock=S.LOCK)
    events, peak, pk_d, trough, tr_d, in_dd = [], eq[0][1], eq[0][0], None, None, False
    for dte, v in eq:
        if v >= peak:
            if in_dd and trough / peak - 1 < -0.2:
                events.append({"peak": pk_d, "trough": tr_d, "recover": dte, "dd": round(trough / peak - 1, 4)})
            peak, pk_d, in_dd, trough = v, dte, False, None
        else:
            in_dd = True
            if trough is None or v < trough: trough, tr_d = v, dte
    if in_dd and trough / peak - 1 < -0.2:
        events.append({"peak": pk_d, "trough": tr_d, "recover": None, "dd": round(trough / peak - 1, 4)})
    events.sort(key=lambda e: e["dd"])
    # 各部分貢獻：時間占比
    from collections import Counter
    cnt = Counter(why[i] for i in m)
    snap = {"data_to": f[-1]["date"], "periods": res, "dd_events": events[:6],
            "time_share": {k: round(v / len(m), 3) for k, v in cnt.items()}}
    os.makedirs(out, exist_ok=True)
    json.dump(snap, open(os.path.join(out, "v1_static.json"), "w", encoding="utf-8"), ensure_ascii=False)
    for k in ("p1", "p2", "all"):
        r = res[k]; print(k, r["from"], r["to"], f"v1 {r['cagr']:.1%} {r['mdd']:.1%} final {r['final']/1e4:.0f}萬 | 買進持有 {r['bh']['cagr']:.1%} {r['bh']['mdd']:.1%}")
    print("回撤事件", events[:6]); print("時間占比", snap["time_share"])
    write_shadow(out, "v1_hist_shadow.json")

def write_shadow(out, name):
    """V1_ENGINE=both 時把新舊比對寫成報告（2027-01-01 核心整合）"""
    if not txbt.SHADOW: return
    tot = len(txbt.SHADOW); bad = [s for s in txbt.SHADOW if s["diff_days"] or s["days"] != s["core_days"]]
    rep = {"calls": tot, "calls_with_diff": len(bad), "examples": bad[:10],
           "結論": "新舊完全相同" if not bad else "有差異，詳見 examples（已知差異見 txbt.run_f_core 說明）"}
    json.dump(rep, open(os.path.join(out, name), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"新舊並跑：{tot} 次計算，{len(bad)} 次有差異 → {name}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "out")
