#!/usr/bin/env python3
"""v1 帳戶計算核心（2027-01-01，GPT 第二輪 P1-01：回測與每日紙上交易共用同一套規則）

規則逐行沿用正式的每日紙上交易 tools/taifex-backtest/v1_daily.py 的 paper()：
  - 第 t 日收盤的目標槓桿 L → 第 t+1 日開盤成交
  - 口數＝四捨五入（L × 權益 ÷ 一口名目），且不超過「權益 ÷ 原始保證金」的整數
  - 原始保證金＝開盤價 × 每點 10 元 × IM_RATIO（8.5%，和 backtest.py 相同）
  - 成本：單邊手續費 17 元＋期交稅 0.002%＋滑價 1 點；轉倉日持倉要買賣各一次
  - 獲利保留：交易帳戶達上次基準 2 倍 → 一半獲利移到預備金
  - 預備金補回：交易帳戶不夠開一口且空手時，從預備金補到 2 口保證金
  - 盤中最低價讓風險指標 < 25% → 以最低價 −2 點斷頭；收盤風險指標 < 40% → 每次減一口（保命規則③）
差別只在輸入的「行情」：每天一筆 bar，由呼叫端決定是哪一種（行情類別寫進結果，畫面要顯示）：
  PROXY_TX  ＝大台 TX 近月真實價格，以每點 10 元模擬微台（代理行情）
  REAL_TMF  ＝微台 TMF 真實價格（真實商品）
  EST_INDEX ＝加權指數開高低＋前一日期貨價差推估（估算行情；目前每日紙上交易用這種）
  BROKER    ＝券商實際成交（實際交易績效，由對帳單另外記錄）
"""
PV, IM_RATIO, FEE, TAX, SLIP = 10, 0.085, 17, 0.00002, 1
LOCK, RISK_CUT, DD_ALERT, LIQ = 0.5, 0.40, -0.50, 0.25
KINDS = {"PROXY_TX": "代理行情（大台價格 × 每點 10 元）", "REAL_TMF": "真實微台行情",
         "EST_INDEX": "估算行情（加權指數＋價差）", "BROKER": "券商實際成交"}


def run(bars, cap=200_000, kind="PROXY_TX", imr=IM_RATIO, fee=FEE, tax=TAX, slip=SLIP, lock=LOCK,
        risk_cut=RISK_CUT, dd_alert=DD_ALERT, why_text=None, start_lots=0):
    """bars：依日期排序的 dict 清單，每筆：
         date、pc（持有合約前一日收盤；轉倉日用新合約）、o、h、l、c、roll（今天是否轉倉）、
         L（前一交易日收盤決定的目標槓桿）、why（原因代碼，可省略）
       回傳 dict：kind、trades、equity（[日期, 總資產, 收盤口數, 收盤價]）、now、stopped"""
    assert kind in KINDS, kind
    why_text = why_text or {}
    E, R, base, n = float(cap), 0.0, float(cap), int(start_lots)
    peak, dd_max = float(cap), 0.0
    trades, equity, stopped = [], [], None
    for b in bars:
        dt, pc, fo, fl, fc = b["date"], b["pc"], b["o"], b["l"], b["c"]
        if b.get("roll") and n:
            E -= n * 2 * (fee + slip * PV + pc * PV * tax)
        E += n * PV * (fo - pc)
        if E >= 2 * base:
            mv = (E - base) * lock; E -= mv; R += mv; base = E; peak = E
            trades.append({"date": dt, "act": "獲利保留", "lots": n, "px": None, "note": f"移 {mv:,.0f} 元到預備金"})
        im = fo * PV * imr
        if E < im and n == 0 and R > 0:
            mv = min(R, 2 * im - E); E += mv; R -= mv; base = E; peak = E
        L = b["L"]
        want = min(int(L * E / (fo * PV) + 0.5), int(max(E, 0) // im))
        want = max(want, 0)
        if want != n:
            E -= abs(want - n) * (fee + fo * PV * tax + slip * PV)
            trades.append({"date": dt, "act": "買進" if want > n else "賣出", "lots": abs(want - n), "hold": want,
                           "px": round(fo), "note": why_text.get(b.get("why"), b.get("why", ""))})
            n = want
        if n and E + n * PV * (fl - fo) < LIQ * n * fl * PV * imr:
            E += n * PV * (fl - 2 - fo)
            trades.append({"date": dt, "act": "斷頭", "lots": n, "hold": 0, "px": round(fl), "note": "風險指標 < 25%"})
            n = 0
        else:
            E += n * PV * (fc - fo)
        cut = 0
        while n and E < risk_cut * n * fc * PV * imr:
            E -= fee + fc * PV * tax + slip * PV; n -= 1; cut += 1
        if cut:
            trades.append({"date": dt, "act": "賣出", "lots": cut, "hold": n, "px": round(fc), "note": "風險指標 < 40%，先減碼"})
        peak = max(peak, E); dd_max = min(dd_max, E / peak - 1) if peak > 0 else dd_max
        equity.append([dt, round(E + R), n, round(fc)])
        if E + R <= 0:                     # 資產歸零：停止
            stopped = dt; break
    return {"kind": kind, "kind_text": KINDS[kind], "trades": trades, "equity": equity, "stopped": stopped,
            "now": {"equity": round(E + R), "trade_acct": round(E), "reserve": round(R), "lots": n,
                    "ret": round((E + R) / cap - 1, 4), "dd": round(E / peak - 1, 4) if peak > 0 else -1.0,
                    "dd_max": round(dd_max, 4), "dd_alert": peak > 0 and E / peak - 1 <= dd_alert}}


def est_index_bars(d, lev, why, basis, start_idx):
    """把 v1_daily.py 的輸入（加權指數日 K d、訊號 lev／why、期貨價差 basis）轉成 bars（估算行情）。
    和 v1_daily.paper() 的價格推估逐行相同。"""
    bars, prev_fc = [], None
    for t in range(start_idx, len(d)):
        dt, o, h, l, c = d[t]
        pdt, pc_idx = d[t - 1][0], d[t - 1][4]
        bprev = basis.get(pdt)
        spread = (bprev["fut"] - bprev["idx"]) if bprev else 0.0
        fo, fh, fl = o + spread, h + spread, l + spread
        fc = basis[dt]["fut"] if dt in basis else c + spread
        if prev_fc is None:
            prev_fc = pc_idx + spread
        roll = bool(bprev and dt in basis and basis[dt]["ct"] != bprev["ct"])
        bars.append({"date": dt, "pc": prev_fc, "o": fo, "h": fh, "l": fl, "c": fc, "roll": roll, "L": lev[t - 1], "why": why[t - 1]})
        prev_fc = fc
    return bars
