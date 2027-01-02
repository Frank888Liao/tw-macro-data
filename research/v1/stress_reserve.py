#!/usr/bin/env python3
"""預備金要放哪裡？四種模式比較（2027-01-03，使用者：「鎖利的錢躺著不動，能不能改買 0050？」）
  refill  ＝現行：翻倍鎖一半，預備金放現金，交易帳戶不夠時補回
  invest  ＝研究：同上，但預備金改買不加槓桿的大盤 ETF（代理 0050，扣管理費與買賣成本）
  locked  ＝永久鎖定，預備金放現金、不補回
  compound＝全額複投，不鎖利
同一個核心（core/v1acct.py）、代理行情（大台 × 10 元）、20 萬、含 2004 起完整 P/C。
兩種測試：① 歷史 2004/7～2026 真實行情 ② 1,000 條 15 年假想行情（120 日區塊重組，同 stress_core.py 的方法）。
用法：python3 research/v1/stress_reserve.py [路徑數，預設 1000]"""
import os, sys, json, random
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "core"), os.path.join(ROOT, "dashboard")]
import stress_core as SC, v1core_bt as VB, v1acct as A

MODES = {"refill": "現行：鎖一半，預備金放現金", "invest": "鎖一半，預備金買大盤 ETF", "locked": "鎖一半，永不補回（現金）", "compound": "全額複投（不鎖利）"}


def hist(mode):
    out = {}
    for name, (a, b) in {"2004/7–2014": ("2004-07-01", "2014-12-31"), "2015–2026": ("2015-01-01", "2026-12-31"), "全期": ("2004-07-01", "2026-12-31")}.items():
        r = A.run(VB.bars(a, b), cap=SC.CAP, kind="PROXY_TX", reserve_mode=mode, check=False)
        eq = [e[1] for e in r["equity"]]; yrs = len(eq) / 245
        pk, mdd = SC.CAP, 0.0
        for v in eq: pk = max(pk, v); mdd = min(mdd, v / pk - 1)
        first = next((r["equity"][k][0] for k, v in enumerate(eq) if v >= SC.TARGET), None)
        out[name] = {"年化": round((eq[-1] / SC.CAP) ** (1 / yrs) - 1, 4), "總資產最大回撤": round(mdd, 4), "期末": round(eq[-1]), "第一次達 2000 萬": first}
    return out


if __name__ == "__main__":
    n_paths = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    res = {"說明": __doc__.split("用法")[0].strip(), "歷史回測": {}, "壓力測試": {}}
    print("== 歷史 2004/7～2026（20 萬）==")
    for m, t in MODES.items():
        h = hist(m); res["歷史回測"][t] = h
        print(f"{t:18s}" + "".join(f"  {k} {v['年化']*100:5.1f}%／{v['總資產最大回撤']*100:4.0f}%" for k, v in h.items())
              + f"  全期期末 {h['全期']['期末']:>12,}  達標 {h['全期']['第一次達 2000 萬']}")
    recs = SC.records(); rng = random.Random(20261107); days = SC.WARM + SC.YEARS * 245
    paths = {m: [] for m in MODES}
    for _ in range(n_paths):
        path = []
        while len(path) < days:
            s = rng.randrange(0, len(recs) - SC.BLOCK); path.extend(recs[s:s + SC.BLOCK])
        bars = SC.path_bars(path[:days])
        for m in MODES: paths[m].append(SC.run_new(bars, m)[0])
    print(f"\n== 壓力測試 {n_paths} 條 15 年路徑 ==")
    for m, t in MODES.items():
        s = SC.summarize(paths[m]); res["壓力測試"][t] = s
        y15 = s["15年"]
        print(f"{t:18s}  15 年中位數 {y15['中位數倍數']:5.1f} 倍  最差 5% {y15['最差5%']:5.2f} 倍  達 2000 萬 {y15['達標2000萬']*100:4.1f}%  "
              f"回撤中位數 {s['最大回撤']['中位數']*100:4.0f}%  回撤>60% {s['最大回撤']['超過60%機率']*100:4.1f}%  跌破 4 萬 {s['跌破4萬機率']*100:.1f}%")
    json.dump(res, open(os.path.join(ROOT, "results", "v1_reserve_modes_2027-01-03.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
