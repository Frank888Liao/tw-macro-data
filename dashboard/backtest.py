#!/usr/bin/env python3
"""台指期（微台）策略回測引擎

資料：加權指數日K（2003-12-19 起），來源 GitHub yopoyuan-star/Z-score（每日由證交所更新），
備援 dmsoul76823-bit/tw-stock-data（2015 起）。
以加權指數（價格指數，不含股利）作為台指期價格的代理；期貨到期收斂到價格指數，因此長期報酬接近，
但忽略了每日正逆價差與轉倉價差。

執行規則（避免偷看未來）：第 t 日收盤算訊號，第 t+1 日開盤成交。
口數為整數，受原始保證金限制；盤中最不利價格若讓風險指標跌破 25% 即以該價強制平倉（斷頭）。
權益不足以開一口微台即視為出局。

用法：python3 backtest.py [輸出目錄]
"""
import csv, json, math, sys, os, urllib.request, io, datetime as dt

SOURCES = [
    "https://raw.githubusercontent.com/yopoyuan-star/Z-score/main/data/taiex.csv",
    "https://raw.githubusercontent.com/dmsoul76823-bit/tw-stock-data/main/data/prices/TAIEX.csv",
]

# 微台規格與成本（保證金以名目比例近似，2026/8 期交所：原始 35,050、維持 26,900）
PV = 10                 # 每點 10 元
IM_RATIO = 0.085        # 原始保證金 ≈ 名目 8.5%
MM_RATIO = IM_RATIO * 26900 / 35050
FEE = 17                # 單邊手續費（使用者 2026-11：微台買賣一趟手續費＋稅約 50 元 → 單邊手續費約 17 元＋稅約 8 元）
TAX = 0.00002           # 期交稅（單邊，名目）
SLIP_PTS = 1            # 單邊滑價 1 點
CAP0 = 200_000
TARGET = 20_000_000
WINDOW_YEARS = 3


def load():
    last_err = None
    for url in SOURCES:
        try:
            raw = urllib.request.urlopen(url, timeout=60).read().decode("utf-8-sig")
            rows = []
            for r in csv.DictReader(io.StringIO(raw)):
                r = {k.lower(): v for k, v in r.items()}
                try:
                    rows.append((r["date"], float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"])))
                except (ValueError, KeyError):
                    continue
            rows.sort()
            # 去重
            out, seen = [], set()
            for r in rows:
                if r[0] not in seen and r[1] > 0:
                    seen.add(r[0]); out.append(r)
            if len(out) > 500:
                return out, url
        except Exception as e:  # noqa
            last_err = e
    raise SystemExit(f"無法取得資料：{last_err}")


# ---------- 指標 ----------
def sma(x, n):
    out, s = [None] * len(x), 0.0
    for i, v in enumerate(x):
        s += v
        if i >= n: s -= x[i - n]
        if i >= n - 1: out[i] = s / n
    return out

def rolling_max(x, n):
    return [max(x[i - n + 1:i + 1]) if i >= n - 1 else None for i in range(len(x))]

def rolling_min(x, n):
    return [min(x[i - n + 1:i + 1]) if i >= n - 1 else None for i in range(len(x))]

def realized_vol(c, n):
    r = [0.0] + [math.log(c[i] / c[i - 1]) for i in range(1, len(c))]
    out = [None] * len(c)
    for i in range(n, len(c)):
        w = r[i - n + 1:i + 1]; m = sum(w) / n
        out[i] = math.sqrt(sum((v - m) ** 2 for v in w) / (n - 1) * 252)
    return out


# ---------- 策略：回傳每日「目標槓桿」（正=做多，負=放空），以當日收盤資訊計算 ----------
def strategies(d):
    c = [r[4] for r in d]
    ma20, ma60, ma120 = sma(c, 20), sma(c, 60), sma(c, 120)
    hi55, lo20 = rolling_max(c, 55), rolling_min(c, 20)
    vol20 = realized_vol(c, 20)
    n = len(c)

    def bh(L):
        return [L] * n

    def ma_long(L):
        return [L if ma60[i] and c[i] > ma60[i] else 0 for i in range(n)]

    def ma_ls(L):
        return [0 if not ma60[i] else (L if c[i] > ma60[i] else -L) for i in range(n)]

    def dual_ma(L):
        return [0 if not ma120[i] else (L if ma20[i] > ma120[i] else 0) for i in range(n)]

    def donchian(L):
        out, pos = [0] * n, 0
        for i in range(n):
            if hi55[i - 1 if i else 0] is None or lo20[i - 1 if i else 0] is None:
                continue
            if pos == 0 and c[i] > hi55[i - 1]: pos = L
            elif pos > 0 and c[i] < lo20[i - 1]: pos = 0
            out[i] = pos
        return out

    def voltarget(L):
        # 趨勢向上時，依波動調整槓桿：目標年化波動 = L × 20%，上限 3L
        out = [0] * n
        for i in range(n):
            if ma120[i] and vol20[i] and c[i] > ma120[i]:
                out[i] = min(3 * L, L * 0.20 / max(vol20[i], 0.05))
        return out

    return {
        "ma60lock": ("季線＋獲利保留", "v1 的前身：60 日均線上做多、跌破空手；帳戶翻倍時把一半獲利鎖進預備金", ma_long, 0.5),
        "bh":       ("買進持有",       "一直做多固定槓桿", bh),
        "ma60":     ("季線多空濾網",   "收盤在 60 日均線上做多，跌破就空手", ma_long),
        "ma60ls":   ("季線多空雙向",   "60 日均線上做多、線下放空", ma_ls),
        "dualma":   ("雙均線",         "20 日均線 > 120 日均線時做多", dual_ma),
        "donchian": ("通道突破",       "收盤創 55 日新高進場，跌破 20 日低點出場", donchian),
        "voltgt":   ("波動率目標",     "半年線之上做多，波動低時加碼、波動高時減碼", voltarget),
    }


# ---------- 回測核心 ----------
def run(d, lev_sig, i0=1, i1=None, cap=CAP0, stop_at=None, lock=None):
    """lev_sig[t] 為第 t 日收盤決定的目標槓桿，於 t+1 開盤執行。回傳每日權益（含鎖住的預備金）與統計。
    lock：交易帳戶翻倍時，把獲利的 lock 比例移到預備金，不再參與槓桿。"""
    i1 = len(d) if i1 is None else i1
    E, n = float(cap), 0
    R, base = 0.0, float(cap)
    eq, trades, liq = [], 0, 0
    status, hit_day, ruin_day = "running", None, None
    for t in range(i0, i1):
        date, o, h, l, cl = d[t]
        pc = d[t - 1][4]
        # 隔夜跳空
        E += n * PV * (o - pc)
        if lock and E >= 2 * base:
            move = (E - base) * lock
            E -= move; R += move; base = E
        # 開盤調整部位
        L = lev_sig[t - 1]
        im = o * PV * IM_RATIO
        if E < im and n == 0:
            status, ruin_day = "ruin", date; eq.append((date, E + R)); break
        want = int(abs(L) * E / (o * PV)) * (1 if L >= 0 else -1)
        cap_n = int(max(E, 0) // im)
        want = max(-cap_n, min(cap_n, want))
        if want != n:
            dn = abs(want - n)
            E -= dn * (FEE + o * PV * TAX + SLIP_PTS * PV)
            trades += dn; n = want
        # 盤中最不利價格檢查斷頭（風險指標 < 25%）
        if n != 0:
            worst = l if n > 0 else h
            e_worst = E + n * PV * (worst - o)
            if e_worst < 0.25 * abs(n) * worst * PV * IM_RATIO:
                # 以最不利價格 + 2 點滑價強制平倉
                px = worst - 2 if n > 0 else worst + 2
                E += n * PV * (px - o) - abs(n) * (FEE + px * PV * TAX)
                n, liq = 0, liq + 1
                E = max(E, 0)
                eq.append((date, E + R))
                if E < cl * PV * IM_RATIO and R <= 0:
                    status, ruin_day = "ruin", date; break
                continue
        E += n * PV * (cl - o)
        # 收盤低於維持保證金：隔日開盤會被追繳減碼（下一輪依權益重算口數即可）
        eq.append((date, E + R))
        if stop_at and E + R >= stop_at:
            status, hit_day = "hit", date; break
        if E <= 0 and R <= 0:
            status, ruin_day = "ruin", date; break
    return {"locked": round(R), "eq": eq, "trades": trades, "liq": liq, "status": status, "hit_day": hit_day, "ruin_day": ruin_day}


def stats(eq, cap=CAP0):
    if len(eq) < 2: return {}
    vals = [v for _, v in eq]
    years = len(vals) / 252
    final = vals[-1]
    cagr = (final / cap) ** (1 / years) - 1 if final > 0 else -1.0
    peak, mdd = cap, 0.0
    for v in vals:
        peak = max(peak, v); mdd = min(mdd, v / peak - 1 if peak > 0 else 0)
    rets = [vals[i] / vals[i - 1] - 1 for i in range(1, len(vals)) if vals[i - 1] > 0]
    m = sum(rets) / len(rets); sd = math.sqrt(sum((r - m) ** 2 for r in rets) / max(1, len(rets) - 1))
    sharpe = m / sd * math.sqrt(252) if sd > 0 else 0
    return {"final": round(final), "cagr": round(cagr, 4), "mdd": round(mdd, 4), "sharpe": round(sharpe, 2), "years": round(years, 2)}


def main(outdir):
    d, src = load()
    strats = strategies(d)
    levs = [1, 2, 3, 5, 8]
    W = int(WINDOW_YEARS * 252)
    starts = list(range(130, len(d) - W, 21))  # 每月一個起點（前 130 日留給指標暖機）

    result = {"generated": dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M"),
              "source": src, "first_date": d[0][0], "last_date": d[-1][0],
              "assumptions": {"cap0": CAP0, "target": TARGET, "window_years": WINDOW_YEARS, "pv": PV,
                              "im_ratio": IM_RATIO, "fee": FEE, "tax": TAX, "slip_pts": SLIP_PTS},
              "strategies": [], "quote": {}, "index_monthly": []}

    # 報價摘要
    c = [r[4] for r in d]
    last = d[-1]
    ma = lambda n: sum(c[-n:]) / n
    m20, m60, m120 = sma(c, 20), sma(c, 60), sma(c, 120)
    result["quote"] = {
        "date": last[0], "open": last[1], "high": last[2], "low": last[3], "close": last[4],
        "chg": round(last[4] - d[-2][4], 2), "chg_pct": round(last[4] / d[-2][4] - 1, 4),
        "ma20": round(ma(20), 2), "ma60": round(ma(60), 2), "ma120": round(ma(120), 2),
        "hi52": max(r[2] for r in d[-252:]), "lo52": min(r[3] for r in d[-252:]),
        "vol20": round(realized_vol(c, 20)[-1], 4),
        "tmf_notional": round(last[4] * PV), "tmf_margin_est": round(last[4] * PV * IM_RATIO),
        "recent": [[r[0], r[1], r[2], r[3], r[4], round(m20[k], 2), round(m60[k], 2), round(m120[k], 2)]
                   for k, r in list(enumerate(d))[-120:]],
    }
    for k in range(0, len(d), 21):
        result["index_monthly"].append([d[k][0], d[k][4]])

    for key, (name, desc, fn, *opt) in strats.items():
        lock = opt[0] if opt else None
        entry = {"key": key, "name": name, "desc": desc, "main": False, "by_lev": []}
        for L in levs:
            sig = fn(L)
            full = run(d, sig, i0=130, lock=lock)
            st = stats(full["eq"])
            # 月度抽樣資金曲線
            curve = [[full["eq"][k][0], round(full["eq"][k][1])] for k in range(0, len(full["eq"]), 21)]
            if full["eq"] and curve[-1][0] != full["eq"][-1][0]:
                curve.append([full["eq"][-1][0], round(full["eq"][-1][1])])
            # 滾動 3 年視窗
            hit = ruin = 0; mults = []
            for s in starts:
                r = run(d, sig, i0=s, i1=s + W, stop_at=TARGET, lock=lock)
                if r["status"] == "hit": hit += 1; mults.append(TARGET / CAP0)
                elif r["status"] == "ruin": ruin += 1; mults.append((r["eq"][-1][1] if r["eq"] else 0) / CAP0)
                else: mults.append(r["eq"][-1][1] / CAP0)
            mults.sort()
            q = lambda p: round(mults[min(len(mults) - 1, int(p * len(mults)))], 3)
            # 目前訊號
            entry["by_lev"].append({
                "lev": L, **st, "status": full["status"], "ruin_day": full["ruin_day"],
                "trades": full["trades"], "liq": full["liq"], "curve": curve, "locked": full["locked"],
                "roll": {"n": len(starts), "hit": round(hit / len(starts), 4), "ruin": round(ruin / len(starts), 4),
                         "p10": q(.1), "p50": q(.5), "p90": q(.9), "best": round(mults[-1], 2)},
                "signal_now": round(sig[-1], 2),
            })
        result["strategies"].append(entry)

    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "backtest.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, separators=(",", ":"))
    print("ok", result["last_date"], len(d), "rows")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "out")
