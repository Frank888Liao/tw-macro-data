"""個股期策略回測引擎（研究用）
資料：使用者 GitHub tw-macro-data/data/tw/prices（2015 起日 K，未還原權息）＋ taiex.csv
規則：第 d 天收盤算訊號 → d+1 開盤成交；報酬用開盤到開盤；單邊成本 0.15%（含手續費、稅、滑價）
股票池：lab_universe.csv 的個股期標的（排除 ETF），每天只看「上市滿 250 天、20 日均成交值前 K 名」
"""
import os, csv, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
D = os.environ.get('SF_DATA', os.path.join(HERE, '..', '..', 'data', 'tw'))
COST = 0.0015
P1 = ('2016-01-04', '2020-12-31'); P2 = ('2021-01-01', '2024-12-31')

def load(universe=None):
    universe = universe or os.path.join(HERE, 'lab_universe.csv')
    codes = [r['code'] for r in csv.DictReader(open(universe, encoding='utf-8'))]
    names = {r['code']: r['name'] for r in csv.DictReader(open(universe, encoding='utf-8'))}
    tx = [r for r in csv.DictReader(open(f'{D}/taiex.csv')) if r['Date'] >= '2014-01-01']
    dates = [r['Date'] for r in tx]; ix = {d: i for i, d in enumerate(dates)}
    T = len(dates); keep = []
    O = np.full((T, len(codes)), np.nan); C = O.copy(); V = O.copy(); Hh = O.copy(); Ll = O.copy()
    for j, c in enumerate(codes):
        f = f'{D}/prices/{c}.csv'
        if not os.path.exists(f): continue
        for r in csv.DictReader(open(f)):
            i = ix.get(r['date'])
            if i is None: continue
            try:
                o, h, l, cl, v = float(r['open']), float(r['high']), float(r['low']), float(r['close']), float(r['volume'])
            except ValueError: continue
            if cl <= 0: continue
            O[i, j] = o if o > 0 else cl; C[i, j] = cl; V[i, j] = v; Hh[i, j] = h; Ll[i, j] = l
    TXC = np.array([float(r['Close']) for r in tx]); TXO = np.array([float(r['Open']) for r in tx])
    return dict(dates=dates, codes=codes, names=names, O=O, C=C, V=V, H=Hh, L=Ll, TXC=TXC, TXO=TXO)

def ffill(a):
    a = a.copy()
    for i in range(1, len(a)):
        m = np.isnan(a[i]); a[i, m] = a[i - 1, m]
    return a

def prep(S, topk=100):
    O, C, V = S['O'], S['C'], S['V']; T, N = C.shape
    Of = ffill(O)
    r = np.zeros((T, N))
    r[:-1] = Of[1:] / Of[:-1] - 1
    r[np.isnan(r)] = 0; r[np.abs(r) > 0.25] = 0      # 減資、分割等公司行動
    # 停牌當天沒開盤：用前值（報酬 0）
    S['R'] = r
    tv = np.nan_to_num(C * V)
    cs = np.cumsum(tv, 0); t20 = np.full_like(tv, np.nan); t20[20:] = (cs[20:] - cs[:-20]) / 20
    S['T20'] = t20
    cnt = np.cumsum(~np.isnan(C), 0)
    elig = (cnt >= 250) & ~np.isnan(C)
    # 每天 20 日均成交值前 topk 名
    E = np.zeros_like(elig)
    for i in range(T):
        idx = np.where(elig[i] & ~np.isnan(t20[i]))[0]
        if len(idx) == 0: continue
        top = idx[np.argsort(-t20[i, idx])[:topk]]
        E[i, top] = True
    S['E'] = E; S['Cf'] = ffill(C)
    return S

def sma(a, n):
    cs = np.nancumsum(a, 0); out = np.full_like(a, np.nan, dtype=float)
    out[n - 1:] = cs[n - 1:] - np.vstack([np.zeros((1,) + a.shape[1:]), cs[:-n]])[: len(a) - n + 1]
    return out / n

def run(S, W, lev=1.0, d0=None, d1=None):
    """W[i]：第 i 天收盤決定的目標權重（每列和 ≤1，可負＝放空）；第 i+1 天開盤成交，賺 R[i+1]"""
    dates = S['dates']; R = S['R']; T = len(dates)
    i0 = dates.index(next(d for d in dates if d >= d0)) if d0 else 0
    i1 = max(i for i, d in enumerate(dates) if d <= d1) if d1 else T - 1
    # 2027-01-01 修正（GPT 審查）：eq[k] ＝「第 t 天開盤、成交扣費後」的資產，日期標 dates[t]，t = i0+1 … i1。
    # 舊版把 t 天開盤到 t+1 天開盤的報酬標在 t−1 天，跨年時 12/31 會算進隔年第一天的漲跌。
    i1 = min(i1, T - 1)
    v = 1.0; w = np.zeros(W.shape[1]); expo = []; turn = 0; eq = []; ds = []
    for t in range(i0 + 1, i1 + 1):
        if v <= 0:                           # 資產歸零：停止交易，之後都是 0（不會變負數再翻正）
            eq.append(0.0); ds.append(dates[t]); expo.append(0.0); continue
        if t > i0 + 1:                       # 先結算昨天開盤到今天開盤
            g = (w * R[t - 1]).sum(); v = max(v * (1 + g), 0.0)
            tot = 1 + g
            if tot > 0: w = w * (1 + R[t - 1]) / tot   # 權重隨價格漂移
        tgt = np.nan_to_num(W[t - 1]) * lev   # 昨天收盤決定、今天開盤成交
        d = np.abs(tgt - w).sum(); turn += d; v *= 1 - d * COST
        w = tgt; eq.append(v); ds.append(dates[t]); expo.append(np.abs(w).sum())
    eq = np.array([1.0] + eq); ds = [dates[i0]] + ds; yrs = max(len(eq) - 1, 1) / 245
    cagr = eq[-1] ** (1 / yrs) - 1 if eq[-1] > 0 else -1
    pk = np.maximum.accumulate(eq); mdd = (eq / pk - 1).min()
    return dict(cagr=cagr, mdd=mdd, eq=eq, ds=ds, expo=float(np.mean(expo)) if expo else 0, turn=turn / yrs)

def both(S, W, lev=1.0):
    a = run(S, W, lev, *P1); b = run(S, W, lev, *P2)
    return a, b

def fmt(a):
    return f"{a['cagr']*100:6.1f}%／{a['mdd']*100:4.0f}%"

def run_lots(S, W, cap=200000, d0='2021-01-04', d1=None, stretch=1.5, mini=None, fee_side=0.0015):
    """整數口版：W 的正權重＝想持有的標的（等權 1/n）；一口名目 ≤ stretch×(權益×w) 才買，口數四捨五入、至少 1 口；
    合約：有小型個股期的用 100 股，否則 2000 股（用當時價格，所以早年偏樂觀）"""
    import json
    mini = mini if mini is not None else set(json.load(open(os.path.join(HERE, 'sf_spec.json')))['mini'])
    dates = S['dates']; Of = ffill(S['O']); Cf = S['Cf']; codes = S['codes']
    i0 = dates.index(next(d for d in dates if d >= d0)); i1 = max(i for i, d in enumerate(dates) if d <= d1) if d1 else len(dates) - 1
    lotsz = np.array([100 if c in mini else 2000 for c in codes])
    cash = cap; pos = np.zeros(len(codes)); eqs = []; held_days = 0; want_days = 0
    for i in range(i0, i1):
        px = Of[i + 1]   # 第 i+1 天開盤成交
        eq = cash + np.nansum(pos * px)
        if eq <= 0:      # 資產歸零：全部平倉、停止交易
            cash, pos = 0.0, np.zeros(len(codes)); eqs.append(0.0); continue
        tgt = np.nan_to_num(W[i]); new = np.zeros_like(pos)
        for j in np.where(tgt > 0)[0]:
            if np.isnan(px[j]): continue
            nom = px[j] * lotsz[j]; budget = eq * tgt[j]
            if pos[j] > 0: new[j] = pos[j]; continue          # 已持有就不調整（減少週轉）
            if nom <= stretch * budget: new[j] = max(1, round(budget / nom)) * lotsz[j]
        want_days += (tgt > 0).sum(); held_days += ((new > 0) & (tgt > 0)).sum()
        tr = np.nansum(np.abs(new - pos) * px); cash -= np.nansum((new - pos) * px) + tr * fee_side; pos = new
        eqs.append(cash + np.nansum(pos * np.nan_to_num(Of[i + 1])))
    eq = np.array([cap] + eqs); yrs = (i1 - i0) / 245   # eq[k]＝第 i0+k 天開盤成交後（k≥1）
    ds = [dates[i0]] + dates[i0 + 1:i1 + 1]
    cagr = (eq[-1] / cap) ** (1 / yrs) - 1 if eq[-1] > 0 else -1
    mdd = (eq / np.maximum.accumulate(eq) - 1).min()
    return dict(cagr=cagr, mdd=mdd, eq=eq, ds=ds, fill=held_days / max(want_days, 1))
