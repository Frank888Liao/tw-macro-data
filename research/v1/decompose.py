#!/usr/bin/env python3
"""V1 獲利來源拆解（2027-01-01，GPT 策略評論「策略拆解實驗」A～J）
全部用同一個帳戶核心（core/v1acct.py）、同一份代理行情（大台 TX 近月 × 每點 10 元）、同樣成本、整數口、20 萬；
另外用 1 億（口數取整誤差可忽略＝理論倍數）跑一次，以及「相同風險」比較（把買進持有的倍數調到和 v1 波動一樣）。
預備金：除了 H 以外一律「全額複投」，讓比較只反映訊號規則；H 是正式版（翻倍鎖一半）。
⚠️ P/C 資料只有 2025-03 起（pcr_hist.csv）＋2026-07 起（chips_daily），所以 F、H 在 2025 年以前等於沒有 P/C 加碼。
用法：V1_RAW=<期交所日資料> [V1_PCR=<pcr_hist.csv>] python3 decompose.py"""
import os, sys, json, math
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [HERE, os.path.join(ROOT, "core"), os.path.join(ROOT, "dashboard")]
import v1core_bt as VB, v1r as V, v1acct as A, strategy as S

if V.DAYS[0] > "2004-03-31":
    raise SystemExit(f"台指期資料只從 {V.DAYS[0]} 開始：請設定 V1_RAW＝期交所完整日資料資料夾")

PERIODS = {"2004/7–2014": V.P1, "2015–2026": V.P2, "全期": (V.P1[0], V.P2[1])}
M60 = V.MA[60]


def after_warmup(L):
    return [x if M60[i] is not None else 0.0 for i, x in enumerate(L)]


def vol20(i):
    if i < 21: return None
    r = [math.log(V.C[k] / V.C[k - 1]) for k in range(i - 19, i + 1)]
    m = sum(r) / 20
    return math.sqrt(sum((x - m) ** 2 for x in r) / 19 * 245)


full, _why = VB.LEV, VB.WHY
no_dip_pc = [0.0 if w.startswith("dip") else l for l, w in zip(full, _why)]
G = V.signals()                                   # 60 日線 3 倍＋大跌搶反彈（不含 P/C）
TARGET = 0.60                                     # J：動態風險——預期波動（倍數 × 20 日波動）超過 60%／年就等比例降倍
J = [l * min(1.0, TARGET / (l * v)) if l > 0 and (v := vol20(i)) else l for i, l in enumerate(full)]

VARIANTS = {
    "A 買進持有 1 倍": (after_warmup([1.0] * V.N), "compound", "市場本身"),
    "B 買進持有 2 倍": (after_warmup([2.0] * V.N), "compound", "槓桿"),
    "C 買進持有 3 倍": (after_warmup([3.0] * V.N), "compound", "高槓桿風險"),
    "D 60 日線 1 倍": (V.signals(lev=1, dip=False), "compound", "均線本身"),
    "E 60 日線 3 倍": (V.signals(lev=3, dip=False), "compound", "均線＋槓桿"),
    "F 60 日線＋P/C": (no_dip_pc, "compound", "情緒指標（P/C 只有 2025-03 起）"),
    "G 60 日線＋搶反彈": (G, "compound", "搶反彈"),
    "H0 完整 V1（不鎖利）": (full, "compound", "全部訊號"),
    "H 完整 V1（正式：翻倍鎖一半）": (full, "refill", "加上獲利鎖定"),
    "I V1＋出場緩衝 2%": (V.signals(bout=2), "compound", "減少來回（不含 P/C）"),
    "J V1＋動態風險": (J, "compound", "預期波動 > 60%／年就降倍"),
}


def run(L, a, b, cap, mode):
    r = A.run(VB.bars(a, b, L), cap=cap, kind="PROXY_TX", reserve_mode=mode, why_text=S.WHY_TEXT, check=False)
    eq = [e[1] for e in r["equity"]]
    yrs = len(eq) / 245
    cagr = (eq[-1] / cap) ** (1 / yrs) - 1 if eq[-1] > 0 else -1.0
    pk, mdd = cap, 0.0
    for x in eq: pk = max(pk, x); mdd = min(mdd, x / pk - 1)
    rets = [eq[k] / eq[k - 1] - 1 for k in range(1, len(eq)) if eq[k - 1] > 0]
    m = sum(rets) / len(rets); vol = math.sqrt(sum((x - m) ** 2 for x in rets) / (len(rets) - 1) * 245)
    inmkt = sum(1 for e in r["equity"] if e[2] > 0) / len(eq)
    trades = sum(1 for t in r["trades"] if t.get("kind") != "預備金補回" and "補回" not in str(t.get("why", "")))
    return dict(cagr=cagr, mdd=mdd, vol=vol, calmar=(cagr / -mdd if mdd < 0 else None), inmkt=inmkt, trades=trades, end=eq[-1])


def bh_same_risk(target_vol, a, b, cap):
    """找買進持有的固定倍數 k，使它的年化波動 ≈ target_vol（二分搜尋，用 1 億避免整數口誤差）"""
    lo, hi = 0.2, 6.0
    for _ in range(18):
        k = (lo + hi) / 2
        v = run(after_warmup([k] * V.N), a, b, 1e8, "compound")["vol"]
        lo, hi = (k, hi) if v < target_vol else (lo, k)
    k = (lo + hi) / 2
    return k, run(after_warmup([k] * V.N), a, b, cap, "compound")


if __name__ == "__main__":
    print(f"資料 {V.DAYS[0]}～{V.DAYS[-1]}；P/C 有資料 {sum(1 for d in V.DAYS if d in VB.PCR)} 天")
    out = {"_說明": __doc__.split("用法")[0].strip()}
    for cap, tag in ((200_000, "20萬"), (1e8, "1億")):
        print(f"\n===== {tag}（{'整數口' if cap < 1e6 else '理論倍數'}） =====")
        print(f"{'版本':26s}" + "".join(f"{p:>30s}" for p in PERIODS))
        out[tag] = {}
        for name, (L, mode, why) in VARIANTS.items():
            row = {p: run(L, a, b, cap, mode) for p, (a, b) in PERIODS.items()}
            out[tag][name] = {p: {k: (round(v, 4) if isinstance(v, float) else v) for k, v in x.items()} for p, x in row.items()}
            print(f"{name:26s}" + "".join(f"  {x['cagr']*100:5.1f}%／{x['mdd']*100:4.0f}% 波動{x['vol']*100:3.0f}% 進出{x['trades']:4d}" for x in row.values()), flush=True)
    print("\n===== 相同風險：買進持有調到和 V1 同樣波動（1 億、理論倍數） =====")
    out["相同風險"] = {}
    for p, (a, b) in PERIODS.items():
        for name in ("H0 完整 V1（不鎖利）", "I V1＋出場緩衝 2%"):
            v = out["1億"][name][p]
            k, bh = bh_same_risk(v["vol"], a, b, 1e8)
            out["相同風險"][f"{p}｜{name}"] = {"v1": v, "bh_k": round(k, 2), "bh": {kk: round(vv, 4) if isinstance(vv, float) else vv for kk, vv in bh.items()}}
            print(f"{p:12s} {name:20s} 年化 {v['cagr']*100:5.1f}%／回撤 {v['mdd']*100:4.0f}%（波動 {v['vol']*100:.0f}%）"
                  f"  vs 買進持有 {k:.2f} 倍 {bh['cagr']*100:5.1f}%／{bh['mdd']*100:4.0f}%（波動 {bh['vol']*100:.0f}%）", flush=True)
    json.dump(out, open(os.path.join(ROOT, "results", "v1_decompose_2027-01-01.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
