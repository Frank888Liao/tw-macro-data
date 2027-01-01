#!/usr/bin/env python3
"""P/C 加碼重新驗證（2027-01-01，使用者下載 2004 起完整 P/C 後；重現 planning/04 的測試）
比較（同一個核心、代理行情、全額複投、1 億＝理論倍數，另附 20 萬整數口）：
  無 P/C      ＝ 60 日線 3 倍＋搶反彈（＝v1 拿掉 P/C）
  有 P/C      ＝ 完整 v1（z>1 進 4 倍、z<0 或跌破季線出）
  一直 4 倍   ＝ 主策略一律 4 倍（看 P/C 是不是只是「多開槓桿」）
  隨機對照組  ＝ 在主策略做多的日子裡，隨機挑「和 P/C 加碼一樣多、一樣長度分布」的區段加到 4 倍，重複 200 次
判定：P/C 要兩段都贏「無 P/C」，而且贏大多數隨機對照組（才代表 P/C 真的挑對日子，不只是多開槓桿）。
用法：python3 research/v1/pcr_check.py"""
import os, sys, json, random, math
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "core"), os.path.join(ROOT, "dashboard")]
import v1core_bt as VB, v1r as V, v1acct as A, decompose as D

PER = {"2004/7–2014": V.P1, "2015–2026": V.P2}
full, why = VB.LEV, VB.WHY
no_pc = [3.0 if w == "main_boost" else l for l, w in zip(full, why)]
all4 = [4.0 if w.startswith("main") else l for l, w in zip(full, why)]


def runs(flags):
    out, i = [], 0
    while i < len(flags):
        if flags[i]:
            j = i
            while j < len(flags) and flags[j]: j += 1
            out.append(j - i); i = j
        else: i += 1
    return out


def random_boost(rng):
    """把 P/C 加碼的每一段（保留長度）隨機搬到主策略做多的日子裡，不重疊"""
    boost_runs = runs([w == "main_boost" for w in why])
    main = [w.startswith("main") for w in why]
    L = list(no_pc); taken = [False] * len(L)
    for n in boost_runs:
        for _ in range(200):
            s = rng.randrange(0, len(L) - n)
            seg = range(s, s + n)
            if all(main[k] and not taken[k] for k in seg):
                for k in seg: L[k] = 4.0; taken[k] = True
                break
    return L


def stat(L, a, b, cap=1e8, mode="compound"):
    x = D.run(L, a, b, cap, mode); return round(x["cagr"], 4), round(x["mdd"], 4)


if __name__ == "__main__":
    print(f"P/C 天數 {len(VB.PCR)}；主策略做多 {sum(1 for w in why if w.startswith('main'))} 天，其中 P/C 加碼 {sum(1 for w in why if w == 'main_boost')} 天"
          f"（{len(runs([w == 'main_boost' for w in why]))} 段）")
    res = {"說明": __doc__.split("用法")[0].strip()}
    for cap, tag in ((1e8, "1億（理論倍數）"), (200_000, "20萬整數口")):
        print(f"\n== {tag} ==")
        res[tag] = {}
        for name, L in (("無 P/C", no_pc), ("有 P/C（v1）", full), ("一直 4 倍", all4)):
            r = {p: stat(L, a, b, cap) for p, (a, b) in PER.items()}
            res[tag][name] = r
            print(f"{name:12s}" + "".join(f"  {p} {v[0]*100:5.1f}%／{v[1]*100:4.0f}%" for p, v in r.items()))
        r = {p: stat(full, a, b, cap, "refill") for p, (a, b) in PER.items()}
        res[tag]["有 P/C（正式：翻倍鎖一半）"] = r
        print(f"{'正式 v1':12s}" + "".join(f"  {p} {v[0]*100:5.1f}%／{v[1]*100:4.0f}%" for p, v in r.items()))
    rng = random.Random(20270101); N = 200
    rand = {p: [] for p in PER}
    for k in range(N):
        L = random_boost(rng)
        for p, (a, b) in PER.items(): rand[p].append(stat(L, a, b))
    print(f"\n== 隨機對照組（{N} 次，1 億） ==")
    res["隨機對照組"] = {}
    for p in PER:
        c = sorted(x[0] for x in rand[p]); m = sorted(x[1] for x in rand[p])
        real = res["1億（理論倍數）"]["有 P/C（v1）"][p][0]
        beat = sum(1 for x in c if real > x) / N
        res["隨機對照組"][p] = {"年化中位數": c[N // 2], "年化 95 百分位": c[int(N * .95)], "回撤中位數": m[N // 2], "P/C 贏過的比例": beat}
        print(f"{p}：隨機年化中位數 {c[N//2]*100:.1f}%（95 百分位 {c[int(N*.95)]*100:.1f}%）、回撤中位數 {m[N//2]*100:.0f}%；"
              f"P/C {real*100:.1f}% 贏過 {beat*100:.0f}% 的隨機組")
    json.dump(res, open(os.path.join(ROOT, "results", "v1_pcr_check_2027-01-01.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
