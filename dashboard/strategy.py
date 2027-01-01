#!/usr/bin/env python3
"""正式版策略 v1（2026-11-07 定案）

輸入：加權指數日K（訊號用）、臺指選擇權 P/C 未平倉比（%）。
輸出：每日收盤決定的「目標槓桿」（名目部位 ÷ 交易帳戶權益），隔天開盤用微台成交。

規則
 1. 主策略：指數收盤 > 60 日均線 → 做多 3 倍；跌破 → 主策略空手。
 2. P/C 加碼：主策略做多時，P/C 未平倉比相對過去 250 日的 z 分數 > 1 → 4 倍；
              之後維持 4 倍，直到 z < 0 或跌破季線（遲滯設計，減少來回進出）。
 3. 搶反彈：季線下、指數單日跌 ≥ 4% → 做多 2 倍；
            收盤站回 20 日均線、持有滿 20 天、或從進場收盤再跌 8% 時出場；站回季線則交給主策略。
 4. 獲利保留：交易帳戶權益達到上次基準的 2 倍時，把獲利的一半移到預備金（不再參與槓桿）。
 5. 只做多，不放空。
"""
import math

MAIN_LEV, BOOST_LEV, DIP_LEV = 3, 4, 2
MA_MAIN, MA_EXIT = 60, 20
PCR_WIN, PCR_Z, PCR_Z_EXIT = 250, 1.0, 0.0
DIP_DROP, DIP_HOLD, DIP_STOP = 0.04, 20, 0.08
LOCK = 0.5


def sma(x, n):
    out, s = [None] * len(x), 0.0
    for i, v in enumerate(x):
        s += v
        if i >= n: s -= x[i - n]
        if i >= n - 1: out[i] = s / n
    return out


def rolling_z(vals, n=PCR_WIN, min_n=60):
    """以過去 n 日（含當日）計算 z 分數；遞推計算，缺值沿用前一日。"""
    z, buf, s, s2 = [None] * len(vals), [], 0.0, 0.0
    last = None
    for i, v in enumerate(vals):
        if v is None:
            v = last
        if v is None:
            continue
        last = v
        buf.append(v); s += v; s2 += v * v
        if len(buf) > n:
            o = buf.pop(0); s -= o; s2 -= o * o
        k = len(buf)
        if k >= min_n:
            m = s / k; var = max(s2 / k - m * m, 0)
            z[i] = (v - m) / math.sqrt(var) if var > 0 else 0.0
    return z


def signals(close, pcr):
    """close：指數收盤序列；pcr：同日 P/C 未平倉比（可含 None）。
    回傳 (lev, why)：lev[i] 為第 i 日收盤決定的目標槓桿；why[i] 為原因代碼。"""
    n = len(close)
    m60, m20 = sma(close, MA_MAIN), sma(close, MA_EXIT)
    pz = rolling_z(pcr)
    lev, why = [0.0] * n, ["warmup"] * n
    dip, entry, days, boost = False, None, 0, False
    for i in range(n):
        if m60[i] is None:
            continue
        c = close[i]
        if c > m60[i]:
            dip = False
            z = pz[i]
            if z is not None and z > PCR_Z:
                boost = True
            elif z is None or z < PCR_Z_EXIT:
                boost = False
            if boost:
                lev[i], why[i] = BOOST_LEV, "main_boost"
            else:
                lev[i], why[i] = MAIN_LEV, "main"
            continue
        boost = False
        if dip:
            days += 1
            if c > m20[i]:
                dip, why[i] = False, "dip_exit_ma20"
            elif days >= DIP_HOLD:
                dip, why[i] = False, "dip_exit_time"
            elif c < entry * (1 - DIP_STOP):
                dip, why[i] = False, "dip_exit_stop"
            else:
                lev[i], why[i] = DIP_LEV, "dip_hold"
                continue
            continue
        if i > 0 and c / close[i - 1] - 1 <= -DIP_DROP:
            dip, entry, days = True, c, 0
            lev[i], why[i] = DIP_LEV, "dip_entry"
            continue
        why[i] = "flat"
    return lev, why, {"ma60": m60, "ma20": m20, "pcr_z": pz}


WHY_TEXT = {
    "main": "站上季線，做多 3 倍", "main_boost": "站上季線且 P/C 偏高，做多 4 倍（P/C z<0 才降回 3 倍）",
    "dip_entry": "季線下單日大跌 ≥4%，搶反彈 2 倍", "dip_hold": "搶反彈持有中（2 倍）",
    "dip_exit_ma20": "搶反彈出場：站回月線", "dip_exit_time": "搶反彈出場：持有滿 20 天",
    "dip_exit_stop": "搶反彈出場：再跌 8% 停損", "flat": "季線下，空手", "warmup": "資料不足",
}
