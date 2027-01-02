#!/usr/bin/env python3
"""v1 帳戶計算核心（2027-01-01，GPT 第二輪 P1-01：回測與每日紙上交易共用同一套規則）

規則逐行沿用正式的每日紙上交易 tools/taifex-backtest/v1_daily.py 的 paper()：
  - 第 t 日收盤的目標槓桿 L → 第 t+1 日開盤成交
  - 口數＝四捨五入（L × 權益 ÷ 一口名目），且不超過「權益 ÷ 原始保證金」的整數
  - 原始保證金＝開盤價 × 每點 10 元 × IM_RATIO（8.5%，和 backtest.py 相同）
  - 成本：單邊手續費 17 元＋期交稅 0.002%＋滑價 1 點；轉倉日持倉要買賣各一次
  - 獲利保留：交易帳戶達上次基準 2 倍 → 一半獲利移到預備金
  - 預備金補回：交易帳戶不夠開一口且空手時，從預備金補到 2 口保證金
  - 盤中最低價讓風險指標 < 25% → 以最低價 −2 點斷頭（帳務 1.0.1 起另扣手續費＋期交稅）；收盤風險指標 < 40% → 每次減一口（保命規則③）
模型假設（2027-01-01 GPT 第三輪 P1-01）：保證金 8.5%、收盤減碼門檻 40%、斷頭門檻 25% 都是「模型假設」，
不是各時期的實際規則；實際保證金會調整、券商可能加收，之後要改成依日期讀取（見 README 待辦）。
預備金模式 reserve_mode（P1-02）：
  refill  ＝有限補回（預設，和正式每日紙上交易相同）：交易帳戶不夠開一口且空手時，從預備金補到 2 口保證金
  locked  ＝永久鎖定：移入預備金後不再拿回交易
  compound＝全額複投：不鎖利，所有資金持續參與複利
  invest  ＝（研究用，2027-01-03）鎖利與補回同 refill，但預備金不放現金、改買不加槓桿的大盤 ETF：
            每天跟著期貨收盤漲跌（代理 0050，期貨已隱含股利與利息），扣 ETF 管理費 0.43%／年；
            移入預備金時扣買進手續費 0.1425%，補回時扣賣出手續費 0.1425%＋證交稅 0.1%
每一次補回都記一筆「預備金補回」事件。回撤分成交易帳戶回撤（dd）與總資產回撤（dd_total）。
差別只在輸入的「行情」：每天一筆 bar，由呼叫端決定是哪一種（行情類別寫進結果，畫面要顯示）：
  PROXY_TX  ＝大台 TX 近月真實價格，以每點 10 元模擬微台（代理行情）
  REAL_TMF  ＝微台 TMF 真實價格（真實商品）
  EST_INDEX ＝加權指數開高低＋前一日期貨價差推估（估算行情；目前每日紙上交易用這種）
  BROKER    ＝券商實際成交（實際交易績效，由對帳單另外記錄）
"""
PV, IM_RATIO, FEE, TAX, SLIP = 10, 0.085, 17, 0.00002, 1
LOCK, RISK_CUT, DD_ALERT, LIQ = 0.5, 0.40, -0.50, 0.25
ACCT_VERSION = "1.0.1"   # 2027-01-01 使用者核准：斷頭也扣手續費＋期交稅（和舊 run_f／lab.js 一致），權益不壓到 0（虧超過保證金就是欠款，保守）
KINDS = {"PROXY_TX": "代理行情（大台價格 × 每點 10 元）", "REAL_TMF": "真實微台行情",
         "EST_INDEX": "估算行情（加權指數＋價差）", "BROKER": "券商實際成交"}


def check_bars(bars, hl=True):
    """資料品質檢查：日期必須嚴格遞增（沒有重複、沒有亂序），價格都要是正數；有問題就直接報錯，不默默算下去"""
    prev = None
    for k, b in enumerate(bars):
        d = b.get("date")
        if not d: raise ValueError(f"第 {k} 筆沒有日期")
        if prev is not None and d <= prev:
            raise ValueError(f"日期重複或順序錯誤：{prev} 之後是 {d}")
        for f in ("pc", "o", "h", "l", "c"):
            v = b.get(f)
            if v is None or not (v == v) or v <= 0:
                raise ValueError(f"{d} 的 {f} 缺漏或不是正數（{v}）；缺少前一日收盤時不可假設價格")
        if hl and (b["l"] > min(b["o"], b["c"]) + 1e-9 or b["h"] < max(b["o"], b["c"]) - 1e-9):
            raise ValueError(f"{d} 的高低價和開收盤矛盾")
        prev = d


def run(bars, cap=200_000, kind="PROXY_TX", imr=IM_RATIO, fee=FEE, tax=TAX, slip=SLIP, lock=LOCK,
        risk_cut=RISK_CUT, dd_alert=DD_ALERT, why_text=None, start_lots=0, reserve_mode="refill", check=True):
    """bars：依日期排序的 dict 清單，每筆：
         date、pc（持有合約前一日收盤；轉倉日用新合約）、o、h、l、c、roll（今天是否轉倉）、
         L（前一交易日收盤決定的目標槓桿）、why（原因代碼，可省略）
       回傳 dict：kind、trades、equity（[日期, 總資產, 收盤口數, 收盤價]）、now、stopped"""
    assert kind in KINDS, kind
    assert reserve_mode in ("refill", "locked", "compound", "invest"), reserve_mode
    R_FEE, R_TAX, R_MGMT = 0.001425, 0.001, 0.0043 / 245
    if check: check_bars(bars, hl=(kind != "EST_INDEX"))   # 估算行情的高低是推估、收盤是真實期貨，可能對不上
    if reserve_mode == "compound": lock = 0.0
    imr_of = imr if callable(imr) else (lambda d, _v=imr: _v)     # 保證金比例可依日期變動（模擬期交所調高保證金）
    why_text = why_text or {}
    tpeak, tdd_max = float(cap), 0.0
    E, R, base, n = float(cap), 0.0, float(cap), int(start_lots)
    peak, dd_max = float(cap), 0.0
    trades, equity, stopped = [], [], None
    for b in bars:
        dt, pc, fo, fl, fc = b["date"], b["pc"], b["o"], b["l"], b["c"]
        if b.get("roll") and n:
            E -= n * 2 * (fee + slip * PV + pc * PV * tax)
        E += n * PV * (fo - pc)
        if reserve_mode == "invest" and R > 0:   # 預備金（大盤 ETF）隔夜漲跌
            R *= fo / pc
        if lock and E >= 2 * base:
            mv = (E - base) * lock; E -= mv; R += mv * (1 - R_FEE if reserve_mode == "invest" else 1); base = E; peak = E
            trades.append({"date": dt, "act": "獲利保留", "lots": n, "px": None, "note": f"移 {mv:,.0f} 元到預備金"})
        mr = imr_of(dt); im = fo * PV * mr
        if E < im and n == 0 and R > 0 and reserve_mode in ("refill", "invest"):
            mv = min(R, 2 * im - E); R -= mv
            E += mv * (1 - R_FEE - R_TAX if reserve_mode == "invest" else 1); base = E; peak = E
            trades.append({"date": dt, "act": "預備金補回", "lots": 0, "px": None, "note": f"從預備金移回 {mv:,.0f} 元"})
        L = b["L"]
        want = min(int(L * E / (fo * PV) + 0.5), int(max(E, 0) // im))
        want = max(want, 0)
        if want != n:
            E -= abs(want - n) * (fee + fo * PV * tax + slip * PV)
            trades.append({"date": dt, "act": "買進" if want > n else "賣出", "lots": abs(want - n), "hold": want,
                           "px": round(fo), "note": why_text.get(b.get("why"), b.get("why", ""))})
            n = want
        if n and E + n * PV * (fl - fo) < LIQ * n * fl * PV * mr:
            px = fl - 2                    # 帳務 1.0.1：以最低價 −2 點成交，另扣手續費＋期交稅
            E += n * PV * (px - fo) - n * (fee + px * PV * tax)
            trades.append({"date": dt, "act": "斷頭", "lots": n, "hold": 0, "px": round(fl), "note": "風險指標 < 25%"})
            n = 0
        else:
            E += n * PV * (fc - fo)
        if reserve_mode == "invest" and R > 0:   # 預備金（大盤 ETF）盤中漲跌、管理費
            R *= (fc / fo) * (1 - R_MGMT)
        cut = 0
        while n and E < risk_cut * n * fc * PV * mr:
            E -= fee + fc * PV * tax + slip * PV; n -= 1; cut += 1
        if cut:
            trades.append({"date": dt, "act": "賣出", "lots": cut, "hold": n, "px": round(fc), "note": "風險指標 < 40%，先減碼"})
        peak = max(peak, E); dd_max = min(dd_max, E / peak - 1) if peak > 0 else dd_max
        tpeak = max(tpeak, E + R); tdd_max = min(tdd_max, (E + R) / tpeak - 1) if tpeak > 0 else tdd_max
        equity.append([dt, round(E + R), n, round(fc)])
        if E + R <= 0:                     # 資產歸零：停止
            stopped = dt; break
    return {"kind": kind, "kind_text": KINDS[kind], "reserve_mode": reserve_mode, "trades": trades, "equity": equity, "stopped": stopped,
            "now": {"equity": round(E + R), "trade_acct": round(E), "reserve": round(R), "lots": n,
                    "ret": round((E + R) / cap - 1, 4), "dd": round(E / peak - 1, 4) if peak > 0 else -1.0,
                    "dd_max": round(dd_max, 4), "dd_alert": peak > 0 and E / peak - 1 <= dd_alert,
                    "dd_total": round((E + R) / tpeak - 1, 4) if tpeak > 0 else -1.0, "dd_total_max": round(tdd_max, 4)}}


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
