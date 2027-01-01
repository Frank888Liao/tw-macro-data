#!/usr/bin/env python3
"""2根漲停＋營收（20 萬、最多抱 2 檔、整數口）的獲利集中度與進場時點檢查（2027-01-01，GPT 策略評論問題四、問題一）
  · 獨立交易筆數（進場到全部出場＝一筆）、勝率、平均賺賠、最大單筆貢獻
  · 前 5 筆佔總損益多少；「移除最好 5 筆」＝把那 5 筆的進場訊號拿掉重跑（空出來的名額可以給別的訊號），不是直接扣掉損益
  · 逐年、逐檔
  · 進場時點：訊號日收盤 → 進場日開盤（沒吃到的跳空）、進場日開盤 → 收盤（買進當天盤中）、之後 5 天
用法：SF_DATA=<data/tw> python3 concentration.py"""
import os, sys, json
from collections import defaultdict
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import sfeng as E, space as SP, ideas  # noqa: F401（ideas 會登記 event 家族）

CFG = dict(fam="event", sig="limitup_2", rk="mom120", ex="tr15", stop=0, tp=0, n=2, mkt="none", topk=150, wt="eq", frev=0.0)
D0 = "2016-01-04"
S = E.prep(E.load(), 150); SP.init(S); W = SP.build(CFG); PRIO = SP.prio_of(CFG)
DATES = S["dates"]; DI = {d: i for i, d in enumerate(DATES)}; CI = {c: j for j, c in enumerate(S["codes"])}
O, C = S["O"], S["Cf"]


def run(Wm, cap_pct=None):
    return E.run_lots(S, Wm, cap=200_000, d0=D0, prio=PRIO, cap_pct=cap_pct, log_trades=True)


def cagr(r):
    return float(r["cagr"]), float(r["mdd"])


def per_year(trades):
    y = defaultdict(lambda: [0, 0, 0.0])
    for t in trades:
        k = t["exit"][:4]; y[k][0] += 1; y[k][1] += t["pnl"] > 0; y[k][2] += t["ret"]
    return {k: {"筆數": v[0], "勝率": round(v[1] / v[0], 3), "平均報酬": round(v[2] / v[0], 4)} for k, v in sorted(y.items())}


def remove_trades(Wm, ts):
    """把指定交易的進場訊號拿掉：從訊號日（進場日前一天）到出場日，該檔權重設 0"""
    Wm = Wm.copy()
    for t in ts:
        j = CI[t["code"]]; a = DI[t["entry"]] - 1; b = DI[t["exit"]]
        Wm[a:b + 1, j] = 0
    return Wm


def timing(trades):
    gap, intra, after = [], [], {k: [] for k in (1, 3, 5)}
    for t in trades:
        i = DI[t["entry"]]; j = CI[t["code"]]
        sig_close = C[i - 1, j]; o = O[i, j]; c = C[i, j]
        if np.isfinite(sig_close) and np.isfinite(o) and o > 0:
            gap.append(o / sig_close - 1); intra.append(c / o - 1)
            for k in after:
                if i + k < len(DATES) and np.isfinite(C[i + k, j]): after[k].append(C[i + k, j] / o - 1)
    f = lambda a: {"平均": round(float(np.mean(a)), 4), "中位數": round(float(np.median(a)), 4), "為正比例": round(float(np.mean(np.array(a) > 0)), 3), "n": len(a)}
    return {"訊號日收盤→進場日開盤（沒吃到的跳空）": f(gap), "進場日開盤→收盤（買進當天盤中）": f(intra),
            **{f"進場開盤→第 {k} 天收盤": f(v) for k, v in after.items()}}


def summary(tag, cap_pct=None):
    r = run(W, cap_pct); ts = r["trades"]
    pnl = np.array([t["pnl"] for t in ts]); tot = pnl.sum()
    order = sorted(ts, key=lambda t: -t["pnl"])
    top5 = order[:5]
    r5 = run(remove_trades(W, top5), cap_pct)
    # 逐次移除：拿掉後重跑會出現新的「最好 5 筆」，再拿一次，看是不是一直有大贏家撐著
    r10 = run(remove_trades(W, top5 + sorted(r5["trades"], key=lambda t: -t["pnl"])[:5]), cap_pct)
    by_code = defaultdict(float)
    for t in ts: by_code[t["code"]] += t["pnl"]
    wins = [t["ret"] for t in ts if t["pnl"] > 0]; loss = [t["ret"] for t in ts if t["pnl"] <= 0]
    out = {
        "年化／最大回撤": [round(x, 4) for x in cagr(r)], "期末": round(float(r["eq"][-1])),
        "獨立交易筆數": len(ts), "未平倉": len(r["open_trades"]), "涉及股票": len(by_code),
        "勝率": round(len(wins) / len(ts), 3), "平均賺": round(float(np.mean(wins)), 4), "平均賠": round(float(np.mean(loss)), 4),
        "前 5 筆佔總損益": round(float(pnl[np.argsort(-pnl)[:5]].sum() / tot), 3) if tot > 0 else None,
        "前 5 筆": [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in t.items() if k in ("code", "entry", "exit", "ret", "pnl")} for t in top5],
        "移除最好 5 筆後 年化／回撤": [round(x, 4) for x in cagr(r5)], "移除最好 5 筆後 期末": round(float(r5["eq"][-1])),
        "再移除新的最好 5 筆（共 10 筆）後": [round(x, 4) for x in cagr(r10)],
        "損益最多的 5 檔": sorted(((c, round(v)) for c, v in by_code.items()), key=lambda x: -x[1])[:5],
        "損益最多 1 檔佔總損益": round(max(by_code.values()) / tot, 3) if tot > 0 else None,
        "逐年（依出場年）": per_year(ts), "進場時點": timing(ts),
    }
    print(f"\n===== {tag} =====")
    for k, v in out.items():
        if k in ("前 5 筆", "逐年（依出場年）", "進場時點"): continue
        print(f"{k}: {v}")
    print("逐年:", {k: f"{v['筆數']}筆 勝{v['勝率']*100:.0f}% 均{v['平均報酬']*100:+.1f}%" for k, v in out["逐年（依出場年）"].items()})
    for k, v in out["進場時點"].items(): print(f"  {k}: 平均 {v['平均']*100:+.2f}%、中位數 {v['中位數']*100:+.2f}%、為正 {v['為正比例']*100:.0f}%（{v['n']} 筆）")
    return out


if __name__ == "__main__":
    res = {"_說明": __doc__.split("用法")[0].strip(), "不限容量": summary("不限容量"), "容量 0.1%": summary("容量 0.1%（現股量代理）", 0.001)}
    json.dump(res, open(os.path.join(ROOT, "results", "sf_concentration_2027-01-01.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
