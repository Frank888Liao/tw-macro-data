import numpy as np, sfeng as E
def month_starts(dates, offset=0):
    """每月第 (offset+1) 個交易日的索引（在那天收盤排名）"""
    out = []; m = None; k = 0
    for i, d in enumerate(dates):
        if d[:7] != m: m = d[:7]; k = 0
        if k == offset: out.append(i)
        k += 1
    return set(out)
def week_starts(dates):
    import datetime as dt
    out = set(); prev = None
    for i, d in enumerate(dates):
        w = dt.date.fromisoformat(d).isocalendar()[:2]
        if w != prev: out.add(i); prev = w
    return out

def mkt_on(S, ma=60, buf=0.0):
    c = S['TXC']; m = E.sma(c.reshape(-1, 1), ma).ravel(); on = np.zeros(len(c), bool); st = False
    for i in range(len(c)):
        if np.isnan(m[i]): continue
        if not st and c[i] > m[i]: st = True
        elif st and c[i] < m[i] * (1 - buf): st = False
        on[i] = st
    return on

def score(S, kind, lb):
    C = S['Cf']; T = len(C); sc = np.full_like(C, np.nan)
    if kind == 'mom':
        sc[lb:] = C[lb:] / C[:-lb] - 1
    elif kind == 'mom_skip':   # 跳過最近 20 天
        sc[lb:] = C[lb - 20:-20] / C[:-lb] - 1 if lb > 20 else np.nan
    elif kind == 'ramom':      # 報酬 ÷ 波動
        r = np.zeros_like(C); r[1:] = C[1:] / C[:-1] - 1
        for i in range(lb, T):
            sd = np.nanstd(r[i - lb + 1:i + 1], 0)
            sc[i] = (C[i] / C[i - lb] - 1) / np.where(sd > 0, sd, np.nan)
    elif kind == 'hi52':       # 離 52 週新高多近
        for i in range(250, T):
            sc[i] = C[i] / np.nanmax(C[i - 249:i + 1], 0)
    return sc

def rotation(S, kind='mom', lb=120, n=3, freq='m', offset=0, ma=0, mkt=None, short_n=0, short_when_off=False, minret=None):
    """輪動：換股日依 score 取前 n 名等權；ma>0 要求個股收盤 > ma 日線；mkt＝大盤濾網（布林陣列，False 時空手或放空）"""
    dates = S['dates']; C = S['Cf']; T, N = C.shape
    sc = score(S, kind, lb)
    days = month_starts(dates, offset) if freq == 'm' else week_starts(dates) if freq == 'w' else set(range(T))
    mav = E.sma(C, ma) if ma else None
    W = np.zeros((T, N)); cur = np.zeros(N)
    for i in range(T):
        if i in days:
            cur = np.zeros(N)
            ok = S['E'][i] & ~np.isnan(sc[i])
            if mav is not None: okl = ok & (C[i] > mav[i])
            else: okl = ok
            on = True if mkt is None else bool(mkt[i])
            if on:
                idx = np.where(okl)[0]
                if minret is not None: idx = idx[sc[i, idx] > minret]
                top = idx[np.argsort(-sc[i, idx])[:n]]
                if len(top): cur[top] = 1.0 / n
            if short_n and (not on or not short_when_off):
                idx = np.where(ok & ((C[i] < mav[i]) if mav is not None else True))[0]
                bot = idx[np.argsort(sc[i, idx])[:short_n]]
                if len(bot):
                    tot = (1.0 if not on else 0.0)
                    cur[bot] = -(1.0 / short_n) * (1 if not on else 0.5)
        W[i] = cur
    return W

def ew(S, freq='m'):
    dates = S['dates']; T, N = S['C'].shape; W = np.zeros((T, N)); days = month_starts(dates); cur = np.zeros(N)
    for i in range(T):
        if i in days:
            idx = np.where(S['E'][i])[0]; cur = np.zeros(N)
            if len(idx): cur[idx] = 1 / len(idx)
        W[i] = cur
    return W

def trend(S, ma=60, buf=0.02, n=5, rank_lb=120, mkt=None):
    """個股版 v1：收盤站上 ma 日線就可以持有，跌破 ma×(1−buf) 出場；同時最多 n 檔（依 rank_lb 漲幅挑最強的補位），等權 1/n"""
    C = S['Cf']; T, N = C.shape; m = E.sma(C, ma); sc = score(S, 'mom', rank_lb)
    W = np.zeros((T, N)); held = set()
    for i in range(T):
        if np.all(np.isnan(m[i])): continue
        on = True if mkt is None else bool(mkt[i])
        held = {j for j in held if C[i, j] >= m[i, j] * (1 - buf) and on}
        if on and len(held) < n:
            ok = np.where(S['E'][i] & (C[i] > m[i]) & ~np.isnan(sc[i]))[0]
            for j in ok[np.argsort(-sc[i, ok])]:
                if len(held) >= n: break
                held.add(int(j))
        for j in held: W[i, j] = 1.0 / n
    return W

def breakout(S, hi=120, vm=2.0, exit_ma=20, n=5, stop=None):
    C = S['Cf']; V = np.nan_to_num(S['V']); T, N = C.shape; m = E.sma(C, exit_ma)
    va = E.sma(V, 20); W = np.zeros((T, N)); held = {}
    for i in range(hi, T):
        mx = np.nanmax(C[i - hi:i], 0)
        held = {j: e for j, e in held.items() if C[i, j] >= m[i, j] and (stop is None or C[i, j] > e * (1 - stop))}
        if len(held) < n:
            ok = np.where(S['E'][i] & (C[i] > mx) & (V[i] > vm * va[i - 1]))[0]
            for j in ok[np.argsort(-(V[i, ok] / va[i - 1, ok]))]:
                if len(held) >= n: break
                if int(j) not in held: held[int(j)] = C[i, j]
        for j in held: W[i, j] = 1.0 / n
    return W

def bear_short(S, n=5, lb=120, ma=60, mkt=None, freq='w'):
    """大盤濾網關閉時，放空 n 檔最弱（lb 日跌最多、且在 ma 日線下）；大盤轉多就回補"""
    dates = S['dates']; C = S['Cf']; T, N = C.shape; sc = score(S, 'mom', lb); m = E.sma(C, ma)
    days = week_starts(dates) if freq == 'w' else month_starts(dates)
    W = np.zeros((T, N)); cur = np.zeros(N)
    for i in range(T):
        if mkt[i]: cur = np.zeros(N)
        elif i in days or not cur.any():
            cur = np.zeros(N)
            ok = np.where(S['E'][i] & (C[i] < m[i]) & ~np.isnan(sc[i]))[0]
            bot = ok[np.argsort(sc[i, ok])[:n]]
            if len(bot): cur[bot] = -1.0 / n
        W[i] = cur
    return W
