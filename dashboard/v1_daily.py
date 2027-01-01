#!/usr/bin/env python3
"""每日：用最新加權指數＋P/C 比算 v1 今日訊號，並從 PAPER_START 起自動模擬紙上交易。
資料：
  加權指數日K     GitHub yopoyuan-star/Z-score（backtest.load）
  P/C 未平倉比    歷史 pcr_hist.csv（使用者自期交所下載）＋ GitHub optoptoptopt/taiwan-futures-daily chips_daily.csv（每日更新）
  台指期近月收盤   GitHub optoptoptopt/taiwan-futures-daily basis_daily.csv（紙上交易成交價用）
用法：python3 v1_daily.py out
"""
import csv, io, json, os, sys, urllib.request
import backtest as B, strategy as S

GH = "https://raw.githubusercontent.com/optoptoptopt/taiwan-futures-daily/main/data/"
PAPER_START = "2027-01-01"     # 紙上交易起算：2027-01-01 之後第一個交易日開盤成交（訊號用前一交易日收盤）；2027-01-01 使用者決定，原 2026-11-09
CAP = 200_000
PV, IMR, FEE, TAX, SLIP = 10, B.IM_RATIO, B.FEE, B.TAX, B.SLIP_PTS
HERE = os.path.dirname(os.path.abspath(__file__))


def gh_csv(name):
    raw = urllib.request.urlopen(GH + name, timeout=60).read().decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(raw)))


def fnum(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return None


def load_pcr():
    p = {}
    with open(os.path.join(HERE, "pcr_hist.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            p[r["date"]] = float(r["pcr_oi"])
    src = "pcr_hist.csv"
    try:
        for r in gh_csv("chips_daily.csv"):
            v = fnum(r.get("PC未平倉比(%)"))
            if v is not None:
                p[r["日期"]] = v
        src += " + chips_daily.csv"
    except Exception as e:  # noqa
        print("! 無法讀取 chips_daily：", e)
    return p, src


def load_basis():
    out = {}
    try:
        for r in gh_csv("basis_daily.csv"):
            c, fc = fnum(r.get("加權指數收盤")), fnum(r.get("近月收盤"))
            if c and fc:
                out[r["日期"]] = {"idx": c, "fut": fc, "ct": r.get("近月合約")}
    except Exception as e:  # noqa
        print("! 無法讀取 basis_daily：", e)
    return out


DD_ALERT = -0.50   # 暫停規則①：交易帳戶自高點回撤 50% → 警示＋重跑回測檢查（不強制停）
RISK_CUT = 0.40    # 暫停規則③


def paper(d, lev, why, basis):
    """紙上交易：第 t 日收盤訊號 → 第 t+1 日開盤成交。
    期貨價格近似：開/高/低 = 指數開高低 + 前一日（期貨收盤 − 指數收盤）價差；收盤 = 實際近月收盤（有資料時）。"""
    start = next((i for i, r in enumerate(d) if r[0] >= PAPER_START), None)
    if start is None:
        return {"start": PAPER_START, "status": "waiting", "trades": [], "equity": []}
    E, R, base, n = float(CAP), 0.0, float(CAP), 0
    peak, dd_max = float(CAP), 0.0      # 交易帳戶高點（獲利保留／補錢後重設）
    trades, equity = [], []
    prev_fc = None
    for t in range(start, len(d)):
        dt, o, h, l, c = d[t]
        pdt, pc_idx = d[t - 1][0], d[t - 1][4]
        bprev = basis.get(pdt)
        spread = (bprev["fut"] - bprev["idx"]) if bprev else 0.0
        fo, fh, fl = o + spread, h + spread, l + spread
        fc = basis[dt]["fut"] if dt in basis else c + spread
        if prev_fc is None:
            prev_fc = pc_idx + spread
        roll = bool(bprev and dt in basis and basis[dt]["ct"] != bprev["ct"])
        if roll and n:
            E -= n * 2 * (FEE + SLIP * PV + prev_fc * PV * TAX)
        E += n * PV * (fo - prev_fc)
        if E >= 2 * base:
            mv = (E - base) * S.LOCK; E -= mv; R += mv; base = E; peak = E
            trades.append({"date": dt, "act": "獲利保留", "lots": n, "px": None, "note": f"移 {mv:,.0f} 元到預備金"})
        im = fo * PV * IMR
        if E < im and n == 0 and R > 0:
            mv = min(R, 2 * im - E); E += mv; R -= mv; base = E; peak = E
        L = lev[t - 1]
        want = min(int(L * E / (fo * PV) + 0.5), int(max(E, 0) // im))
        if want != n:
            cost = abs(want - n) * (FEE + fo * PV * TAX + SLIP * PV)
            E -= cost
            trades.append({"date": dt, "act": "買進" if want > n else "賣出", "lots": abs(want - n), "hold": want,
                           "px": round(fo), "note": S.WHY_TEXT.get(why[t - 1], why[t - 1])})
            n = want
        if n and E + n * PV * (fl - fo) < 0.25 * n * fl * PV * IMR:
            E += n * PV * (fl - 2 - fo) - n * (FEE + (fl - 2) * PV * TAX); trades.append({"date": dt, "act": "斷頭", "lots": n, "hold": 0, "px": round(fl), "note": "風險指標 < 25%"})
            n = 0
        else:
            E += n * PV * (fc - fo)
        cut = 0
        while n and E < RISK_CUT * n * fc * PV * IMR:   # 暫停規則③：風險指標 < 40% 收盤先砍一口
            E -= FEE + fc * PV * TAX + SLIP * PV; n -= 1; cut += 1
        if cut:
            trades.append({"date": dt, "act": "賣出", "lots": cut, "hold": n, "px": round(fc), "note": "風險指標 < 40%，先減碼"})
        peak = max(peak, E); dd_max = min(dd_max, E / peak - 1)
        prev_fc = fc
        equity.append([dt, round(E + R), n, round(fc)])
    return {"start": PAPER_START, "status": "running", "trades": trades, "equity": equity,
            "now": {"equity": round(E + R), "trade_acct": round(E), "reserve": round(R), "lots": n,
                    "ret": round((E + R) / CAP - 1, 4), "dd": round(E / peak - 1, 4), "dd_max": round(dd_max, 4),
                    "dd_alert": E / peak - 1 <= DD_ALERT}}


HEALTH_URL = "https://raw.githubusercontent.com/Frank888Liao/tw-macro-data/main/data/health.json"


def load_health():
    """讀 GitHub 排程產生的資料檢查報告；讀不到回傳 None（閘門會視同失敗）"""
    try:
        return json.loads(urllib.request.urlopen(HEALTH_URL, timeout=30).read().decode("utf-8"))
    except Exception as e:  # noqa
        print("! 讀不到 health.json：", e); return None


def apply_gate(rep, strategy, lots_now, lots_want):
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "core"))
    import datahealth
    return datahealth.apply_gate(rep, strategy, lots_now, lots_want)


def main(out):
    d, src = B.load()
    pcr, psrc = load_pcr()
    basis = load_basis()
    close = [r[4] for r in d]
    pv = [pcr.get(r[0]) for r in d]
    lev, why, ind = S.signals(close, pv)
    i = len(d) - 1
    last = d[i]
    fut_px = basis.get(last[0], {}).get("fut") or last[4]
    notional = fut_px * PV
    L = lev[i]
    lots = min(int(L * CAP / notional + 0.5), int(CAP // (notional * IMR))) if L else 0
    hist = [{"date": d[k][0], "close": close[k], "lev": lev[k], "why": why[k],
             "pcr": pv[k], "pcr_z": None if ind["pcr_z"][k] is None else round(ind["pcr_z"][k], 2)} for k in range(i - 19, i + 1)]
    res = {
        "date": last[0], "close": last[4], "chg_pct": round(last[4] / d[i - 1][4] - 1, 4),
        "ma60": round(ind["ma60"][i], 2), "ma20": round(ind["ma20"][i], 2),
        "pcr": pv[i], "pcr_date": max(k for k in pcr if k <= last[0]), "pcr_z": None if ind["pcr_z"][i] is None else round(ind["pcr_z"][i], 2),
        "lev": L, "why": why[i], "why_text": S.WHY_TEXT.get(why[i], why[i]),
        "fut_px": fut_px, "lots_20w": lots, "actual_lev_20w": round(lots * notional / CAP, 2),
        "recent": hist, "paper": paper(d, lev, why, basis), "sources": {"index": src, "pcr": psrc},
    }
    # 2027-01-01 資料時效閘門（core/datahealth.py）：資料過期／失敗時只允許減倉；讀不到報告也擋下
    health = load_health()
    held = (res["paper"].get("now") or {}).get("lots", 0) if isinstance(res["paper"], dict) else 0
    allowed, note = apply_gate(health, "tx.v1", held, lots)
    res["gate"] = {"allowed_lots": allowed, "note": note, "level": (health or {}).get("level", "🔴"),
                   "checked_at": (health or {}).get("checked_at"), "state": ((health or {}).get("gate", {}).get("tx.v1") or {}).get("state", "禁止新倉")}
    os.makedirs(out, exist_ok=True)
    json.dump(res, open(os.path.join(out, "v1.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("v1", res["date"], res["why_text"], "槓桿", L, "微台", lots, "口；P/C", res["pcr"], "z", res["pcr_z"],
          "| 紙上交易", res["paper"]["status"], "| 資料閘門", res["gate"]["state"], res["gate"]["note"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "out")
