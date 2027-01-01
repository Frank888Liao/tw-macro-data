#!/usr/bin/env python3
"""同一份 20 萬的資金模式 v3（2027-01-01，GPT 第四輪 P1-02／P1-03；v2 見 modes2.py，保留當紀錄）
第四輪修改：
  · D 月底再平衡先檢查「可移轉資金」，不足就只移能移的部分、其餘延到下個月（不強迫減倉）：
      台指期可移出 ＝ 權益 − 持有口數 × 原始保證金（保證金要留著）
      個股期可移出 ＝ 現金餘額（權益 − 持倉名目；因為個股期合併曝險 ≤ 1.0 × 權益，移出後不能讓現有持倉超限）
    移入的一方沒有限制。資金移轉本身不收費；再平衡不會直接下單，而是下一個交易日兩戶依新資金調整口數，
    那些交易的手續費、稅、滑價都照常計入。
  · 除了月底回撤，另外輸出每日收盤回撤、最長回本天數、台指期最低風險指標（權益 ÷ 原始保證金）、延後次數。
  · 個股期引擎已含第四輪 P0 修正（停牌不成交、容量不足一口不賣、成本後曝險）。
────────── 以下為 v2 說明 ──────────
  A：20 萬只做台指期 v1（core/v1acct.py，代理行情 TX×10）
  B：20 萬只做個股期「2根漲停＋營收 2 檔」（research/sf run_lots，取整後合併曝險 ≤ 1.0 倍）
  C：固定拆分、兩戶各自複利、錢不互相支援
  D：每月最後一個交易日收盤「統一估值」→ 總資產依比例重新分配 → 下個月兩戶各自用分到的實際資金算整數口
     （台指期帶著原本口數接續、個股期帶著原本持股接續，不會被迫平倉再買回；資金移轉本身不算交易成本）
共同設定：台指期一律「全額複投」（不鎖利），讓比較只反映資金模式；鎖利另見 research/v1/stress_core.py。
績效以「每月底收盤」的總資產計算（月底估值；日內回撤會更深，之後補日頻）。
成交容量：這一版還沒限制（見 capacity.py），所以個股期在資金變大後的數字偏高。
用法：V1_RAW=<期交所日資料> SF_DATA=<data/tw> python3 modes2.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [os.path.join(HERE, "v1"), os.path.join(HERE, "sf"), os.path.join(ROOT, "core"), os.path.join(ROOT, "dashboard")]
import numpy as np
import v1core_bt as VB, v1acct as A
import sfeng as E, space as SP, ideas as ID

D0, D1, CAP = "2016-01-04", "2026-12-31", 200_000
CAP_PCT = None      # 成交容量上限（現股成交量代理），capacity.py 會設定
PER = {"2016–2020": ("2016-01", "2020-12"), "2021–2024": ("2021-01", "2024-12"), "2025 起（已看過）": ("2025-01", "2026-12")}
SF_CFG = dict(fam="event", sig="limitup_2", rk="mom120", ex="tr15", stop=0, tp=0, n=2, mkt="none", topk=150, wt="eq", frev=0.0)
S = E.prep(E.load(), 150); SP.init(S); W_SF = SP.build(SF_CFG); PRIO = SP.prio_of(SF_CFG)
DATES = S["dates"]; CF = S["Cf"]
BARS = VB.bars(D0, D1)
if not BARS or BARS[0]["date"] > "2016-01-31":      # 第四輪除錯：沒設 V1_RAW 時會默默用到很短的測試資料 → 直接報錯
    raise SystemExit(f"台指期資料只從 {BARS[0]['date'] if BARS else '無'} 開始：請設定 V1_RAW＝期交所完整日資料資料夾")
MONTHS = sorted({d[:7] for d in DATES if D0 <= d <= D1})


def v1_month(m, cap, lots):
    bs = [b for b in BARS if b["date"][:7] == m]
    if not bs or cap <= 0: return cap, lots, [], None
    r = A.run(bs, cap=cap, kind="PROXY_TX", reserve_mode="compound", start_lots=lots, check=False)
    daily = [(e[0], e[1]) for e in r["equity"]]
    risk = [e[1] / (e[2] * e[3] * A.PV * A.IM_RATIO) for e in r["equity"] if e[2] > 0]
    last = r["equity"][-1]
    im_used = last[2] * last[3] * A.PV * A.IM_RATIO
    return last[1], r["now"]["lots"], daily, (min(risk) if risk else None), im_used


def sf_month(m, cap, pos, cash):
    idx = [i for i, d in enumerate(DATES) if d[:7] == m]
    if not idx or idx[0] == 0 or cap <= 0: return cap, pos, cash, []
    r = E.run_lots(S, W_SF, cap=cap, d0=DATES[idx[0] - 1], d1=DATES[idx[-1]], prio=PRIO,
                   start_pos=pos, start_cash=cash if pos is not None else cap, cap_pct=CAP_PCT)
    pos, cash = r["pos"], r["cash"]
    close_val = cash + float(np.nansum(pos * np.nan_to_num(CF[idx[-1]])))     # 月底「收盤」估值（統一估值時間）
    daily = list(zip(r["ds"][1:], r["eq_close"]))
    return close_val, pos, cash, daily


def transfer(need, a_eq, a_im, b_cash):
    """月底再平衡的實際移轉金額（第四輪 P1-02）。need > 0：個股期 → 台指期；< 0：台指期 → 個股期。
    台指期可移出＝權益 − 已用原始保證金；個股期可移出＝現金餘額（權益 − 持倉名目）。移入方不設限。
    回傳 (實際移轉, 可移出上限)；實際移轉的絕對值 ≤ 需要的絕對值。"""
    if need > 0:
        free = max(0.0, b_cash); return min(need, free), free
    free = max(0.0, a_eq - a_im); return -min(-need, free), free


def simulate(w, rebalance, log=None):
    """w＝台指期比例；rebalance=True 為 D、False 為 C（w=1 → A、w=0 → B）。
    回傳 (每月底總資產, 每日收盤總資產 dict, 附加統計)"""
    a_eq, a_lots, a_im = CAP * w, 0, 0.0
    b_eq, b_pos, b_cash = CAP * (1 - w), None, None
    out = []; da = {}; db = {}; min_risk = None; deferred = 0; short_total = 0.0
    for m in MONTHS:
        if w > 0:
            r = v1_month(m, a_eq, a_lots)
            if len(r) == 5:
                a_eq, a_lots, dly, rk, a_im = r; da.update(dly)
                if rk is not None: min_risk = rk if min_risk is None else min(min_risk, rk)
        if w < 1:
            b_eq, b_pos, b_cash, dly = sf_month(m, b_eq, b_pos, b_cash); db.update(dly)
        tot = (a_eq if w > 0 else 0) + (b_eq if w < 1 else 0)
        out.append((m, tot))
        if rebalance and 0 < w < 1 and tot > 0:          # 月底收盤後：先算可移轉資金，再移轉
            need = tot * w - a_eq                          # >0：個股期 → 台指期；<0：台指期 → 個股期
            amt, free = transfer(need, a_eq, a_im, b_cash if b_cash is not None else b_eq)
            if abs(amt) < abs(need) - 1:
                deferred += 1; short_total += abs(need) - abs(amt)
                if log is not None: log.append({"month": m, "need": round(need), "moved": round(amt), "free": round(free)})
            a_eq += amt; b_eq -= amt
            if b_cash is not None: b_cash -= amt
    # 每日收盤總資產：兩戶日期聯集、缺的日子沿用前值
    days = sorted(set(da) | set(db)); la = CAP * w; lb = CAP * (1 - w); daily = {}
    for d in days:
        la = da.get(d, la); lb = db.get(d, lb); daily[d] = (la if w > 0 else 0) + (lb if w < 1 else 0)
    return out, daily, dict(min_risk=min_risk, deferred=deferred, deferred_amt=short_total)


def recovery_days(vals, ds):
    """最長回本天數（日曆天）：從創高到下一次回到那個高點"""
    import datetime as dt
    best = 0; peak = vals[0]; pk_d = ds[0]
    for v, d in zip(vals, ds):
        if v >= peak: peak = v; pk_d = d
        else:
            best = max(best, (dt.date.fromisoformat(d) - dt.date.fromisoformat(pk_d)).days)
    return best


def metrics(sim):
    series, daily, extra = sim if isinstance(sim, tuple) else (sim, {}, {})
    res = {}; v = np.array([CAP] + [x[1] for x in series], float); ms = [None] + [x[0] for x in series]
    for k, (a, b) in PER.items():
        idx = [i for i, m in enumerate(ms) if m and a <= m <= b]
        e = v[idx[0] - 1:idx[-1] + 1]; yrs = (len(e) - 1) / 12
        res[k] = ((e[-1] / e[0]) ** (1 / yrs) - 1 if e[-1] > 0 and e[0] > 0 else -1, float((e / np.maximum.accumulate(e) - 1).min()))
    yrs = (len(v) - 1) / 12
    res["全期"] = ((v[-1] / v[0]) ** (1 / yrs) - 1 if v[-1] > 0 else -1, float((v / np.maximum.accumulate(v) - 1).min()))
    res["期末"] = v[-1]
    if daily:
        ds = sorted(daily); dv = np.array([CAP] + [daily[d] for d in ds], float)
        res["每日回撤"] = float((dv / np.maximum.accumulate(dv) - 1).min())
        res["最長回本天"] = recovery_days(list(dv[1:]), ds)
    res.update(extra)
    return res


if __name__ == "__main__":
    rows = {"A 只做台指期": (1.0, False), "B 只做個股期": (0.0, False)}
    for w in (0.5, 0.7, 0.3):
        rows[f"C 固定 {int(w*100)}/{int(100-w*100)}"] = (w, False)
        rows[f"D 每月再平衡 {int(w*100)}/{int(100-w*100)}（整數口）"] = (w, True)
    out = {}; logs = {}
    cols = list(PER) + ["全期"]
    print(f"{'模式':30s}" + "".join(f"{c:>18s}" for c in cols) + "  每日回撤  最長回本     期末  延後")
    for k, (w, rb) in rows.items():
        lg = []; m = metrics(simulate(w, rb, lg)); logs[k] = lg
        out[k] = {c: [round(m[c][0], 4), round(m[c][1], 4)] for c in cols} | {
            "end": round(m["期末"]), "daily_mdd": round(m.get("每日回撤", 0), 4), "recovery_days": m.get("最長回本天"),
            "min_risk": (round(m["min_risk"], 3) if m.get("min_risk") else None), "deferred": m["deferred"], "deferred_amt": round(m["deferred_amt"])}
        print(f"{k:30s}" + "".join(f"  {m[c][0]*100:6.1f}%／{m[c][1]*100:4.0f}%" for c in cols)
              + f"  {m.get('每日回撤', 0)*100:6.0f}%  {m.get('最長回本天', 0):6d}天  {m['期末']:>11,.0f}  {m['deferred']}", flush=True)
    out["_延後紀錄"] = logs
    json.dump(out, open(os.path.join(ROOT, "results", "modes3_2027-01-01.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
