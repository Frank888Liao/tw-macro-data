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

def run_lots(S, W, cap=200000, d0='2021-01-04', d1=None, stretch=1.5, mini=None, fee_side=0.0015, max_expo=1.0, prio=None, start_pos=None, start_cash=None, cap_pct=None,
             margin_rate=0.135, max_margin_use=None, stress_drop=None, max_stress_loss=None, log_trades=False):
    """整數口版：W 的正權重＝想持有的標的（等權 1/n）；一口名目 ≤ stretch×(權益×w) 才買，口數四捨五入、至少 1 口；
    合約：有小型個股期的用 100 股，否則 2000 股（用當時價格，所以早年偏樂觀）
    2027-01-01 第三輪（GPT P0-02）：取整後再做一次合併檢查——全部持倉名目 ≤ max_expo × 權益（預設 1.0＝不自動加槓桿）。
    已持有的部位先佔額度；新倉依排名（prio 大＝優先，同分用代號）處理，放不下就減口數，一口都放不下就放棄。
    回傳多了 reject（放棄的新倉次數）、cut（減少口數次數）、max_expo_seen（實際出現過的最大曝險）。
    2027-01-01 第四輪（GPT P0-01／P0-02／P1-01）：
    · 估值價格（向前填補）和成交價格（當天原始開盤）分開：當天沒有開盤價（停牌）→ 不得買賣，部位原樣保留、繼續佔曝險。
    · 開盤就鎖跌停（高＝低 ≤ 前收 91.5%）不得賣；開盤就鎖漲停（高＝低 ≥ 前收 108.5%）不得買。
    · 容量不足一口就是 0 口（取消「至少賣 1 口」）：容量 0.9 口 → 0、1.5 口 → 1、3.8 口 → 3。
    · 曝險檢查用「扣掉這次交易成本後的權益」：全部持倉名目 ≤ max_expo ×（權益 − 賣出成本 − 買進成本）。
    · 三道檢查（GPT 第四輪問題 2）：名目 ≤ max_expo × 權益；保證金（名目 × margin_rate）≤ max_margin_use × 權益；
      壓力損失（名目 × stress_drop，例如全部持股同時跌 20%）≤ max_stress_loss × 權益。三者都是名目的固定倍數，
      所以合併成「有效上限＝三者最小值」；沒設定的不檢查。回傳 limit_by＝實際卡住的是哪一道。
    多回傳 blocked_halt（停牌擋下的賣出次數）、blocked_limit（鎖跌停擋下的賣出次數）、cap_zero（容量 0 口賣不掉的次數）。"""
    import json
    mini = mini if mini is not None else set(json.load(open(os.path.join(HERE, 'sf_spec.json')))['mini'])
    dates = S['dates']; O = S['O']; Of = ffill(O); Cf = S['Cf']; codes = S['codes']
    H = S.get('H'); L = S.get('L')
    i0 = dates.index(next(d for d in dates if d >= d0)); i1 = max(i for i, d in enumerate(dates) if d <= d1) if d1 else len(dates) - 1
    lotsz = np.array([100 if c in mini else 2000 for c in codes])
    cash = cap; pos = np.zeros(len(codes)); eqs = []; held_days = 0; want_days = 0; rej = cut = 0; mx = 0.0
    b_halt = b_lim = cap_zero = 0; eqc = []; trades = []; opn = {}
    lims = {'名目曝險': max_expo}
    if max_margin_use is not None: lims['保證金使用'] = max_margin_use / margin_rate
    if max_stress_loss is not None and stress_drop: lims['壓力損失'] = max_stress_loss / stress_drop
    limit_by = min(lims, key=lims.get); max_expo = lims[limit_by]
    if cap_pct:                        # 成交容量（2027-01-01）：每檔每天最多成交「前 20 天現股成交量中位數 × cap_pct」股
        if 'Vmed20' not in S:          # 只用到第 i 天收盤為止的資料（第 i+1 天開盤成交），不偷看未來
            from numpy.lib.stride_tricks import sliding_window_view
            V = S['V'].astype(float); med = np.full_like(V, np.nan)
            med[19:] = np.nanmedian(sliding_window_view(V, 20, axis=0), axis=-1)
            S['Vmed20'] = med
        VMED = S['Vmed20']; cap_fill = cap_drop = 0
    if start_pos is not None:          # 接續上一段（資金模式 D 每月再平衡用）：帶著持倉與現金開始
        pos = np.array(start_pos, float); cash = float(start_cash)

    def cap_lots(i, j):                # 容量可成交口數（無條件捨去；沒有成交量資料＝0）
        lim = VMED[i, j] * cap_pct if np.isfinite(VMED[i, j]) else 0.0
        return int(lim // lotsz[j])

    for i in range(i0, i1):
        px = Of[i + 1]                 # 估值價格（停牌用最後一個價格）
        tp = O[i + 1]                  # 成交價格：當天原始開盤，NaN＝停牌不能成交
        halt = ~np.isfinite(tp)
        if H is not None and L is not None:
            flat = np.isfinite(H[i + 1]) & (H[i + 1] == L[i + 1])
            lock_dn = flat & (H[i + 1] <= Cf[i] * 0.915)
            lock_up = flat & (L[i + 1] >= Cf[i] * 1.085)
        else:
            lock_dn = lock_up = np.zeros(len(codes), bool)
        eq = cash + np.nansum(pos * px)
        if eq <= 0:      # 資產歸零：全部平倉、停止交易
            cash, pos = 0.0, np.zeros(len(codes)); eqs.append(0.0); continue
        tgt = np.nan_to_num(W[i]); new = np.zeros_like(pos)
        cand = np.where(tgt > 0)[0]
        for j in cand:                                         # 已持有就不調整（減少週轉），先佔額度
            if pos[j] > 0: new[j] = pos[j]
        for j in np.where((pos > 0) & (tgt <= 0))[0]:          # 要賣的部位
            if halt[j]: new[j] = pos[j]; b_halt += 1; continue       # 停牌：不能賣，原樣保留
            if lock_dn[j]: new[j] = pos[j]; b_lim += 1; continue     # 開盤鎖跌停：賣不掉
            if cap_pct:                                              # 每天最多賣容量上限，賣不完隔天繼續賣
                sell = cap_lots(i, j) * lotsz[j]
                if sell == 0: cap_zero += 1
                if sell < pos[j]: new[j] = pos[j] - sell; cap_drop += 1
        fee_sell = np.nansum(np.abs(new - pos) * np.nan_to_num(tp)) * fee_side   # 賣出只會發生在有開盤價的標的
        held = np.nansum(new * px); bought = 0.0
        key = lambda j: (-(prio[i, j] if prio is not None and np.isfinite(prio[i, j]) else 0.0), codes[j])
        for j in sorted((j for j in cand if pos[j] == 0 and not halt[j] and not lock_up[j]), key=key):
            nom = tp[j] * lotsz[j]; budget = eq * tgt[j]
            if nom > stretch * budget: continue                # 一口超過分配額 1.5 倍：買不起
            q = max(1, round(budget / nom))
            if cap_pct:                                        # 進場口數不超過容量上限；一口都不行就買不到
                qc = cap_lots(i, j)
                if qc < 1: cap_fill += 1; continue
                if q > qc: q = qc; cap_fill += 1
            # 交易後檢查：held + bought + q·nom ≤ max_expo ×（eq − fee_sell − fee_side·(bought + q·nom)）
            room = max_expo * (eq - fee_sell - fee_side * bought) - held - bought
            fit = int(max(room, 0) // (nom * (1 + max_expo * fee_side)))
            if fit < 1: rej += 1; continue                     # 合併曝險放不下一口：放棄
            if q > fit: q = fit; cut += 1
            new[j] = q * lotsz[j]; bought += q * nom
        want_days += (tgt > 0).sum(); held_days += ((new > 0) & (tgt > 0)).sum()
        d = new - pos; tpx = np.where(d != 0, np.nan_to_num(tp), 0.0)
        if log_trades:                                          # 逐筆交易（進場到全部出場＝一筆；分批出場合併）
            for j in np.where(d != 0)[0]:
                amt = abs(d[j]) * tpx[j]; fee = amt * fee_side
                if pos[j] == 0:
                    opn[j] = dict(code=codes[j], entry=dates[i + 1], px_in=float(tpx[j]), shares=float(new[j]), cost=amt + fee, proceeds=0.0)
                elif j in opn:
                    opn[j]['proceeds'] += amt - fee
                    if new[j] == 0:
                        t = opn.pop(j); t.update(exit=dates[i + 1], px_out=float(tpx[j]), pnl=t['proceeds'] - t['cost'],
                                                 ret=t['proceeds'] / t['cost'] - 1); trades.append(t)
        cash -= np.sum(d * tpx) + np.sum(np.abs(d) * tpx) * fee_side; pos = new
        eq_after = cash + np.nansum(pos * px)
        if eq_after > 0: mx = max(mx, np.nansum(pos * px) / eq_after)
        eqs.append(eq_after)
        eqc.append(cash + np.nansum(pos * np.nan_to_num(Cf[i + 1])))   # 當天收盤估值（每日回撤用）
    eq = np.array([cap] + eqs); yrs = (i1 - i0) / 245   # eq[k]＝第 i0+k 天開盤成交後（k≥1）
    ds = [dates[i0]] + dates[i0 + 1:i1 + 1]
    cagr = (eq[-1] / cap) ** (1 / yrs) - 1 if eq[-1] > 0 else -1
    mdd = (eq / np.maximum.accumulate(eq) - 1).min()
    return dict(cagr=cagr, mdd=mdd, eq=eq, ds=ds, fill=held_days / max(want_days, 1), reject=rej, cut=cut, max_expo_seen=round(float(mx), 4),
                pos=pos, cash=cash, lotsz=lotsz, cap_limited=(cap_fill if cap_pct else 0), cap_slow_exit=(cap_drop if cap_pct else 0),
                blocked_halt=b_halt, blocked_limit=b_lim, cap_zero=cap_zero, limit_by=limit_by, eff_expo=round(float(max_expo), 4),
                eq_close=np.array(eqc), trades=trades, open_trades=list(opn.values()), nominal=float(np.nansum(pos * np.nan_to_num(Cf[i1]))))
