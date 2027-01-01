#!/usr/bin/env python3
"""v1 壓力測試：區塊拆組蒙地卡羅（block bootstrap）。
把 2004–2026 的真實日資料（加權指數、台指期近月、P/C 比）切成 60 日區塊，隨機抽取接成新的 15 年行情，
在每條假想行情上跑 v1。保留了區塊內的波動群聚、跳空、正逆價差與 P/C 的關係，但打亂了歷史的先後順序。"""
import sys, json, os, random, math
import backtest as B, txbt, chips, strategy as S

BLOCK, YEARS, WARM, N_PATHS = 60, 15, 300, 1000


def build_records(folder):
    d, f, m = txbt.align(folder + "/fut_tx.csv")
    pcr = chips.load_pcr(folder + "/pcr.csv")
    pv, last = [], None
    for r in d:
        v = pcr.get(r[0], last); pv.append(v); last = v
    recs = []
    for k in range(1, len(f)):
        i, ip = m[k], m[k - 1]
        if i != ip + 1:      # 指數與期貨日期不連續就跳過
            continue
        fr = f[k]
        recs.append((d[i][4] / d[ip][4],                                  # 指數收盤報酬
                     fr["o"] / fr["pc"], fr["h"] / fr["pc"], fr["l"] / fr["pc"], fr["c"] / fr["pc"],
                     fr["roll"], pv[i]))
    return recs


def synth(recs, rng, days):
    out = []
    while len(out) < days:
        s = rng.randrange(0, len(recs) - BLOCK)
        out.extend(recs[s:s + BLOCK])
    return out[:days]


def run_path(path, start_level=40000.0):
    close, frows = [start_level], []
    fc = start_level
    for (ri, o, h, l, c, roll, p) in path:
        close.append(close[-1] * ri)
        pc = fc
        frows.append({"date": "", "o": pc * o, "h": pc * h, "l": pc * l, "c": pc * c, "pc": pc, "roll": roll})
        fc = pc * c
    pcr = [None] + [p for *_, p in path]
    lev, _, _ = S.signals(close[1:], pcr[1:])
    eq, _, _ = txbt.run_f(frows, lev, WARM, len(frows), lock=S.LOCK)
    vals = [v for _, v in eq]
    # 出局（權益不足一口保證金）後不再交易：剩餘天數沿用最後權益
    return vals + [vals[-1]] * (len(frows) - WARM - len(vals))


def summarize(paths_eq):
    cap, tgt = B.CAP0, B.TARGET
    res = {"n": len(paths_eq)}
    yrs = [3, 5, 10, 15]
    for y in yrs:
        k = y * 252 - 1
        vals = sorted(e[min(k, len(e) - 1)] / cap for e in paths_eq)
        N = len(vals)
        res[f"y{y}"] = {"p5": round(vals[int(N * .05)], 2), "p25": round(vals[int(N * .25)], 2), "p50": round(vals[N // 2], 2),
                        "p75": round(vals[int(N * .75)], 2), "p95": round(vals[int(N * .95)], 2),
                        "hit": round(sum(1 for e in paths_eq if max(e[:k + 1]) >= tgt) / N, 4),
                        "loss": round(sum(1 for v in vals if v < 1) / N, 4)}
    mdds = []
    ruin = 0
    for e in paths_eq:
        peak, mdd = cap, 0
        for v in e:
            peak = max(peak, v); mdd = min(mdd, v / peak - 1)
        mdds.append(mdd)
        if min(e) < 0.2 * cap: ruin += 1
    mdds.sort(); N = len(mdds)
    res["mdd"] = {"p50": round(mdds[N // 2], 3), "p10": round(mdds[int(N * .1)], 3), "p1": round(mdds[int(N * .01)], 3),
                  "gt60": round(sum(1 for x in mdds if x < -0.6) / N, 4), "gt80": round(sum(1 for x in mdds if x < -0.8) / N, 4)}
    res["ruin"] = round(ruin / N, 4)   # 任何時候跌破本金兩成（剩 4 萬以下）
    return res


def main(folder, out="out"):
    recs = build_records(folder)
    rng = random.Random(20261107)
    days = WARM + YEARS * 252
    eqs = []
    for p in range(N_PATHS):
        eqs.append(run_path(synth(recs, rng, days)))
    res = summarize(eqs)
    res.update({"block": BLOCK, "years": YEARS, "records": len(recs)})
    json.dump(res, open(os.path.join(out, "v1_stress.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    write_shadow(out, "v1_stress_shadow.json")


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
