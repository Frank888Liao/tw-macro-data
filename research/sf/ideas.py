"""第三批：點子大全。
1. event（個股事件進場＋統一出場規則）：成交量倍數、突破均線、黃金交叉、箱型突破、布林收斂突破、跳空、漲停、連紅、
   底部反轉、抗跌股、長下影、跌停反彈、睽違一年新高、營收加速、營收好但股價落後…
   出場：持有 N 天／跌破某均線／移動停損；另可加固定停損、停利；大盤濾網。
2. mevent（大盤事件 → 挑股）：大盤單日／5 日大跌、融資維持率跌破、融資急減。
3. season（季節性）：族群月份季節性（只用過去年份算，走動式，沒有偷看未來）、固定主題（航空、貨櫃、食品…）、春節前、月底月初。
4. indmom（族群動能）、lowvol（低波動）。
全部：第 i 天收盤判斷、i+1 開盤成交。"""
import numpy as np, itertools, csv, os, json, datetime as dt
import sfeng as E, space as SP
from space import C as CACHE, sma, vsma, mom, hi, rollmax, vol, rets, revenue, mkt, days, pick

def _S(): return SP._S

def rollmin(n):
    def f():
        from numpy.lib.stride_tricks import sliding_window_view
        c = _S()['Cf']; cc = np.where(np.isnan(c), np.inf, c); out = np.full_like(c, np.nan)
        out[n - 1:] = sliding_window_view(cc, n, axis=0).min(axis=-1); out[np.isinf(out)] = np.nan; return out
    return CACHE(('rmin', n), f)
def roll(a, n, fn):
    from numpy.lib.stride_tricks import sliding_window_view
    out = np.full_like(a, np.nan, dtype=float); out[n - 1:] = fn(sliding_window_view(a, n, axis=0), axis=-1); return out
def shift(a, k=1):
    out = np.full_like(a, np.nan, dtype=float); out[k:] = a[:-k]; return out

# ---------------- 個股事件訊號（布林矩陣） ----------------
def sig(name):
    def f():
        S = _S(); Cf = S['Cf']; O = E.ffill(S['O']); H = E.ffill(S['H']); L = E.ffill(S['L']); V = np.nan_to_num(S['V'])
        pc = shift(Cf); va = shift(vsma(20)); up = Cf / pc - 1
        p = name.split('_'); k = p[0]
        if k == 'vol':        # vol_3_up：量 > 3 倍且收紅漲 ≥3%
            return (V > float(p[1]) * va) & (up >= 0.03) & (Cf > O)
        if k == 'volhi':      # volhi_2_60：量 > 2 倍且創 60 日新高
            n = int(p[2]); return (V > float(p[1]) * va) & (Cf >= rollmax(n))
        if k == 'dry':        # 量縮到 120 日最低後突破 20 日高
            v20 = vsma(20); dry = shift(v20) <= roll(np.nan_to_num(v20), 120, np.min) * 1.05
            return dry & (Cf > shift(rollmax(20)))
        if k == 'cross':      # cross_60：站上 60 日線，之前至少 10 天在線下
            m = sma(int(p[1])); below = (Cf < m).astype(float)
            return (Cf > m) & (shift(Cf) <= shift(m)) & (roll(np.nan_to_num(shift(below)), 10, np.sum) >= 10)
        if k == 'gc':         # gc_20_60：短均線上穿長均線
            a, b = sma(int(p[1])), sma(int(p[2])); return (a > b) & (shift(a) <= shift(b))
        if k == 'box':        # box_60：60 日區間 < 20% 後突破
            n = int(p[1]); mx = shift(rollmax(n)); mn = shift(rollmin(n)); return (mx / mn - 1 < 0.20) & (Cf > mx)
        if k == 'squeeze':    # 布林寬度 120 日最低附近後站上上軌
            m = sma(20); sd = roll(np.nan_to_num(Cf), 20, np.std); w = 4 * sd / m
            low = shift(w) <= roll(np.nan_to_num(w, nan=9), 120, np.min) * 1.1
            return low & (Cf > m + 2 * sd)
        if k == 'gap':        # gap_3：開盤跳空 > 前日高 3% 且收紅
            return (O > shift(H) * (1 + float(p[1]) / 100)) & (Cf > O)
        if k == 'limitup':    # limitup_1／limitup_2：漲停（≥9.5%）1 天／連 2 天
            lu = (up >= 0.095) & (up <= 0.105)   # 排除減資、恢復交易等公司行動
            return lu if p[1] == '1' else lu & (shift(up) >= 0.095)
        if k == 'red':        # red_5：連 5 天收漲
            u = (up > 0).astype(float); return roll(np.nan_to_num(u), int(p[1]), np.sum) >= int(p[1])
        if k == 'bottom':     # bottom_30：離 250 日低點反彈 30%（第一次），且還在 250 日線下
            lo = rollmin(250); x = float(p[1]) / 100; c1 = Cf >= lo * (1 + x); c0 = shift(Cf) < shift(lo) * (1 + x)
            return c1 & c0 & (Cf < sma(240))
        if k == 'rs':         # 抗跌：大盤 20 日跌 >5%、個股 20 日仍上漲；在大盤站回 20 日線那天進場
            tx = S['TXC']; m20 = E.sma(tx.reshape(-1, 1), 20).ravel()
            back = (tx > m20) & (shift(tx.reshape(-1, 1)).ravel() <= shift(m20.reshape(-1, 1)).ravel())
            tx20 = np.full(len(tx), np.nan); tx20[20:] = tx[20:] / tx[:-20] - 1
            weak_recent = roll(np.nan_to_num((tx20 < -0.05).astype(float)).reshape(-1, 1), 20, np.max).ravel() > 0
            st = mom(20) > 0
            return st & (back & weak_recent)[:, None]
        if k == 'hammer':     # 長下影：下影 > 2 倍實體、收在當日上 1/3，之前 10 日跌 >8%
            body = np.abs(Cf - O); lower = np.minimum(Cf, O) - L; rng = H - L
            return (lower > 2 * body) & (Cf >= L + rng * 2 / 3) & (shift(mom(10)) < -0.08)
        if k == 'strong':     # strong_7：漲 ≥7% 且收在當日最高 5% 以內
            return (up >= float(p[1]) / 100) & (up <= 0.105) & (Cf >= H - (H - L) * 0.05)
        if k == 'lu3':        # 連 3 天漲停
            lu = (up >= 0.095) & (up <= 0.105); return lu & shift(lu.astype(float)).astype(bool) & shift(lu.astype(float), 2).astype(bool)
        if k == 'lu2in5':     # 5 天內有 2 根漲停（不一定連續），今天是第 2 根
            lu = ((up >= 0.095) & (up <= 0.105)).astype(float)
            return (lu > 0) & (roll(np.nan_to_num(shift(lu)), 4, np.sum) >= 1)
        if k == 'lufirst':    # 睽違 60 天的第一根漲停
            lu = ((up >= 0.095) & (up <= 0.105)).astype(float)
            return (lu > 0) & (roll(np.nan_to_num(shift(lu)), 60, np.sum) == 0)
        if k == 'luvol':      # luvol_3：漲停且量 > 3 倍
            return (up >= 0.095) & (up <= 0.105) & (V > float(p[1]) * va)
        if k == 'tvjump':     # tvjump_30：20 日均成交值排名，從 60 天前的 100 名外跳進前 30
            t = np.nan_to_num(S['T20']); rk = CACHE('tvrank', lambda: (-t).argsort(1).argsort(1).astype(float))
            return (rk < float(p[1])) & (shift(rk, 60) >= 100)
        if k == 'rshi':       # 相對大盤強度創 120 日新高（個股÷加權指數），且個股本身離 120 日高點 >5%
            rs = Cf / S['TXC'][:, None]; rsmax = roll(np.nan_to_num(rs), 120, np.max)
            return (rs >= rsmax) & (Cf < rollmax(120) * 0.95)
        if k == 'rshi2':      # 相對強度創新高＋個股也創 120 日新高
            rs = Cf / S['TXC'][:, None]; rsmax = roll(np.nan_to_num(rs), 120, np.max)
            return (rs >= rsmax) & (Cf >= rollmax(120))
        if k == 'lupull':     # 10 天內有連 2 天漲停，之後回檔到 5 日線以下（等拉回再買）
            lu = ((up >= 0.095) & (up <= 0.105)).astype(float); lu2 = lu * shift(lu)
            had = roll(np.nan_to_num(lu2), 10, np.max) > 0
            return had & (Cf < sma(5)) & (shift(Cf) >= shift(sma(5)))
        if k == 'lowpos':     # 股價位階低（離 250 日高點 >40%）但近三月營收年增 >30% 且站上月線
            y1, y3, h12 = revenue(); return (Cf < rollmax(250) * 0.6) & (y3 > 0.3) & (Cf > sma(20)) & (shift(Cf) <= shift(sma(20)))
        if k == 'limitdown':  # 跌停（≤−9.5%）隔天買
            return up <= -0.095
        if k == 'firsthi':    # 睽違：創 250 日新高，而且之前 120 天都沒有創
            nh = (Cf >= rollmax(250)).astype(float)
            return (nh > 0) & (roll(np.nan_to_num(shift(nh)), 120, np.sum) == 0)
        if k == 'revacc':     # 營收年增連 3 個月上升且 > 20%（用公布後的資料）
            y1, y3, h12 = revenue(); a = y1; b = shift(a, 21); c = shift(a, 42)
            return (a > b) & (b > c) & (a > 0.2) & (Cf > sma(20)) & (a != b)
        if k == 'revlag':     # 營收年增 > 30% 但近 60 日股價下跌（股價落後）
            y1, y3, h12 = revenue(); return (y3 > 0.3) & (mom(60) < 0) & (Cf > sma(20))
        if k == 'obv':        # OBV 創 60 日新高但股價沒創新高（籌碼先行）
            obv = np.cumsum(np.sign(np.nan_to_num(Cf - pc)) * V, 0)
            return (obv >= roll(obv, 60, np.max)) & (Cf < rollmax(60) * 0.95)
        raise KeyError(name)
    return CACHE(('sig', name), lambda: np.nan_to_num(f(), nan=0).astype(bool))

SIGS = (['vol_2_up', 'vol_3_up', 'vol_5_up', 'volhi_2_20', 'volhi_2_60', 'volhi_3_120', 'dry'] +
        [f'cross_{m}' for m in (20, 60, 120, 240)] + ['gc_5_20', 'gc_10_60', 'gc_20_60', 'gc_50_200'] +
        ['box_20', 'box_60', 'squeeze', 'gap_2', 'gap_4', 'limitup_1', 'limitup_2', 'red_4', 'red_6',
         'bottom_20', 'bottom_40', 'rs', 'hammer', 'limitdown', 'firsthi', 'revacc', 'revlag', 'obv'])

def rank_score(r):
    S = _S()
    if r == 'volr': return CACHE('volr', lambda: np.nan_to_num(S['V']) / np.maximum(shift(vsma(20)), 1))
    if r == 'mom120': return mom(120)
    if r == 'liq': return np.nan_to_num(S['T20'])
    if r == 'lowvol': return -vol(60)

def event(c):
    S = _S(); Cf = S['Cf']; T, N = Cf.shape; en = sig(c['sig']); sc = rank_score(c['rk']); on = mkt(c['mkt'])
    if c.get('fma'): en = en & (Cf > sma(c['fma']))
    if c.get('frev') is not None: en = en & (np.nan_to_num(revenue()[0], nan=-9) > c['frev'])
    if c.get('fmom'): en = en & (np.nan_to_num(mom(120), nan=-9) > 0)
    ex = c['ex']; n = c['n']; stop = c['stop']; tp = c['tp']
    mex = sma(int(ex[2:])) if ex.startswith('ma') else None
    W = np.zeros((T, N)); held = {}   # j -> [進場日, 進場價, 最高價]
    for i in range(1, T):
        if c['mkt'] != 'none' and not on[i]: held = {}; continue
        keep = {}
        for j, (d0, p0, pk) in held.items():
            x = Cf[i, j]; pk = max(pk, x); age = i - d0
            if stop and x < p0 * (1 - stop): continue
            if tp and x > p0 * (1 + tp): continue
            if ex[0] == 'h' and age >= int(ex[1:]): continue
            if mex is not None and x < mex[i, j]: continue
            if ex.startswith('tr') and x < pk * (1 - int(ex[2:]) / 100): continue
            if age >= 120: continue
            keep[j] = [d0, p0, pk]
        held = keep
        if len(held) < n:
            idx = np.where(en[i] & S['E'][i])[0]
            idx = np.array([j for j in idx if j not in held], int)
            if len(idx):
                s = np.nan_to_num(sc[i, idx], nan=-1e9)
                for j in idx[np.argsort(-s)][:n - len(held)]: p = SP.fill(i, j); held[int(j)] = [i, p, p]   # 高點＝成交價起算、之後每天收盤取大
        for j in held: W[i, j] = 1.0 / n
    return W

# ---------------- 大盤事件 → 挑股 ----------------
def margin():
    def f():
        S = _S(); ix = {d: i for i, d in enumerate(S['dates'])}; T = len(S['dates'])
        ratio = np.full(T, np.nan); amt = np.full(T, np.nan)
        for r in csv.DictReader(open(os.path.join(E.D, 'margin.csv'))):
            i = ix.get(r['date'])
            if i is None: continue
            try: ratio[i] = float(r['ratio']); amt[i] = float(r['amount_k'])
            except ValueError: pass
        return E.ffill(ratio.reshape(-1, 1)).ravel(), E.ffill(amt.reshape(-1, 1)).ravel()
    return CACHE('margin', f)

def mtrig(name):
    def f():
        S = _S(); tx = S['TXC']; T = len(tx); out = np.zeros(T, bool)
        p = name.split('_'); k = p[0]; x = float(p[1])
        if k == 'tx1': out[1:] = tx[1:] / tx[:-1] - 1 <= -x / 100
        elif k == 'tx5': out[5:] = tx[5:] / tx[:-5] - 1 <= -x / 100
        elif k == 'tx20': out[20:] = tx[20:] / tx[:-20] - 1 <= -x / 100
        elif k == 'mr':      # 融資維持率跌破 x
            r, _ = margin(); out = np.nan_to_num(r, nan=999) < x
        elif k == 'mcut':    # 融資餘額從 20 日高點減少 x%
            _, a = margin(); mx = np.array([np.nanmax(a[max(0, i - 19):i + 1]) if i >= 19 else np.nan for i in range(T)])
            out = np.nan_to_num(a / mx - 1, nan=0) <= -x / 100
        return out
    return CACHE(('mtrig', name), f)

def mevent(c):
    S = _S(); Cf = S['Cf']; T, N = Cf.shape; tr = mtrig(c['trig']); n = c['n']
    pk = {'mom120': lambda: mom(120), 'fall': lambda: -mom(10), 'liq': lambda: np.nan_to_num(S['T20']), 'lowvol': lambda: -vol(60)}[c['pick']]()
    tx = S['TXC']; m20 = E.sma(tx.reshape(-1, 1), 20).ravel(); W = np.zeros((T, N)); held = None; d0 = 0
    for i in range(20, T):
        if held is not None:
            ex = c['ex']; age = i - d0
            if (ex[0] == 'h' and age >= int(ex[1:])) or (ex == 'm20' and (tx[i] > m20[i] or age >= 60)): held = None
        if held is None and tr[i]:
            ok = np.where(S['E'][i] & ~np.isnan(pk[i]))[0]; held = ok[np.argsort(-pk[i, ok])[:n]]; d0 = i
        if held is not None and len(held): W[i, held] = 1.0 / n
    return W

# ---------------- 季節性 ----------------
THEMES = {'航空': ['2610', '2618', '6757'], '貨櫃航運': ['2603', '2609', '2615'], '散裝航運': ['2605', '2606'],
          '食品': ['1216', '1210'], '金融': ['2881', '2882', '2884', '2885', '2886', '2891', '2892'],
          '塑化': ['1301', '1303', '1326', '6505'], '鋼鐵': ['2002', '2006', '2027'], '水泥': ['1101', '1102'],
          '營建': ['2520', '2542', '2548'], '電信': ['2412', '3045', '4904'], '紡織成衣': ['1476', '1477', '1402'],
          '觀光運動': ['9914', '9904', '9938'], '面板': ['2409', '3481', '6116'], '記憶體': ['2408', '2344', '2337', '3006'],
          '蘋果概念': ['2317', '2474', '3008', '4938', '6269'], 'PC': ['2353', '2357', '2376', '2377', '2382']}

def season(c):
    """kind='theme'：固定主題在 m0 月起持有 L 個月（每年重複）；kind='wf'：族群月份季節性（走動式，只用過去 ≥3 年算），
    每月初挑歷史同月平均報酬最高的 k 個族群，每族群取成交值最大的 m 檔"""
    S = _S(); Cf = S['Cf']; T, N = Cf.shape; ds = S['dates']; W = np.zeros((T, N))
    cidx = {code: j for j, code in enumerate(S['codes'])}
    if c['kind'] == 'theme':
        js = [cidx[x] for x in THEMES[c['theme']] if x in cidx]
        months = {((c['m0'] - 1 + t) % 12) + 1 for t in range(c['L'])}
        for i, d in enumerate(ds):
            if int(d[5:7]) in months:
                ok = [j for j in js if not np.isnan(S['C'][i, j]) or i > 0]
                for j in ok: W[i, j] = 1.0 / len(js)
        # 在上一個月最後一天收盤決定 → 第一個交易日開盤持有：把權重往前移一天
        W[:-1] = W[1:]; return W
    ind = SP.industry(); K = c['k']; M = c['m']
    ms = sorted(days('m', 0)); hist = {}   # (族群, 月份) -> [歷年報酬]
    for a, b in zip(ms[:-1], ms[1:]):
        i0 = a
        mon = int(ds[i0][5:7]); yr = int(ds[i0][:4])
        # 先依過去資料挑族群（決定日＝上個月最後一天 i0-1）
        best = []
        for g in set(ind):
            h = [x for (yy, x) in hist.get((g, mon), []) if yy < yr]
            if len(h) >= c['minyr']: best.append((np.mean(h), g))
        best.sort(reverse=True); chosen = [g for v, g in best[:K] if v > c['thr']]
        if chosen and i0 >= 1:
            w = np.zeros(N); cnt = 0; picks = []
            for g in chosen:
                js = np.where((ind == g) & S['E'][i0 - 1])[0]
                js = js[np.argsort(-np.nan_to_num(S['T20'][i0 - 1, js]))[:M]]; picks += list(js)
            if picks:
                for j in picks: w[j] = 1.0 / (K * M)
                W[i0 - 1:b - 1] = w
        # 記錄這個月各族群的實際報酬（月底才知道，給之後年份用）
        r = Cf[b - 1] / Cf[a - 1] - 1 if a >= 1 else None
        if r is not None:
            for g in set(ind):
                js = np.where((ind == g) & S['E'][a - 1])[0]
                if len(js): hist.setdefault((g, mon), []).append((yr, float(np.nanmean(r[js]))))
    return W

def calendar(c):
    """cny：春節前 n 個交易日持有動能前 10 名；tom：月底最後 a 天到月初第 b 天持有成交值前 20 名"""
    S = _S(); Cf = S['Cf']; T, N = Cf.shape; ds = S['dates']; W = np.zeros((T, N)); dd = [dt.date.fromisoformat(x) for x in ds]
    if c['kind'] == 'cny':
        gaps = [i for i in range(1, T) if (dd[i] - dd[i - 1]).days >= 5 and dd[i].month in (1, 2, 3)]
        sc = mom(120)
        for g in gaps:
            st = g - c['n'] - 1
            if st < 1: continue
            ok = np.where(S['E'][st] & ~np.isnan(sc[st]))[0]; top = ok[np.argsort(-sc[st, ok])[:10]]
            for i in range(st, g - 1 + c['after']): W[i, top] = 0.1
        return W
    # tom
    month_end = [i for i in range(T - 1) if ds[i][:7] != ds[i + 1][:7]]
    for e in month_end:
        st = e - c['a']; en = e + c['b']
        if st < 1 or en >= T: continue
        ok = np.where(S['E'][st])[0]; top = ok[np.argsort(-np.nan_to_num(S['T20'][st, ok]))[:20]]
        for i in range(st, en): W[i, top] = 0.05
    return W

def indmom(c):
    S = _S(); Cf = S['Cf']; T, N = Cf.shape; ind = SP.industry(); sc = mom(c['lb']); dd = days('m', 0); on = mkt(c['mkt'])
    W = np.zeros((T, N)); cur = np.zeros(N)
    for i in range(T):
        if i in dd:
            cur = np.zeros(N)
            if on[i]:
                ok = S['E'][i] & ~np.isnan(sc[i]); gs = {}
                for j in np.where(ok)[0]: gs.setdefault(ind[j], []).append(j)
                rk = sorted(((np.median(sc[i, js]), g) for g, js in gs.items() if len(js) >= 3), reverse=True)[:c['k']]
                for _, g in rk:
                    js = np.array(gs[g]); top = js[np.argsort(-sc[i, js])[:c['m']]]
                    cur[top] = 1.0 / (c['k'] * c['m'])
        elif c['mkt'] != 'none' and not on[i]: cur = np.zeros(N)
        W[i] = cur
    return W

def lowvol(c):
    S = _S(); T, N = S['Cf'].shape; v = vol(c['lb']); dd = days('m', 0); on = mkt(c['mkt']); W = np.zeros((T, N)); cur = np.zeros(N)
    mf = sma(60)
    for i in range(T):
        if i in dd:
            cur = np.zeros(N)
            if on[i]:
                ok = S['E'][i] & ~np.isnan(v[i]) & (v[i] > 0)
                if c['trend']: ok &= S['Cf'][i] > mf[i]
                idx = np.where(ok)[0]; top = idx[np.argsort(v[i, idx])[:c['n']]]; cur[top] = 1.0 / c['n']
        elif c['mkt'] != 'none' and not on[i]: cur = np.zeros(N)
        W[i] = cur
    return W

SP.FAM.update({'event': event, 'mevent': mevent, 'season': season, 'cal': calendar, 'indmom': indmom, 'lowvol': lowvol})

def grid_r4():
    """第 4 輪：(a) 事件＋濾網（個股季線、營收年增、120 日漲幅）兩訊號同時成立；(b) 漲停家族加密；(c) 40 日動能週輪動加密"""
    out = []
    sigs = ['limitup_1', 'limitup_2', 'gap_2', 'gap_4', 'red_4', 'vol_5_up', 'volhi_2_60', 'strong_7', 'strong_9', 'lufirst', 'luvol_3', 'luvol_5', 'obv', 'firsthi']
    for s_, rk, ex, n, fma, frev, fmom, mk in itertools.product(sigs, ('mom120', 'volr'), ('tr8', 'tr10', 'tr15', 'h10', 'h20', 'ma20', 'ma60'), (3, 5),
                                                             (0, 60), (None, 0.0, 0.2), (0, 1), ('none', 'v1')):
        out.append(dict(fam='event', sig=s_, rk=rk, ex=ex, stop=0, tp=0, n=n, mkt=mk, topk=150, wt='eq', fma=fma, frev=frev, fmom=fmom))
    for s_, rk, ex, n, stop, tp, topk in itertools.product(('limitup_2', 'lufirst', 'luvol_3'), ('mom120', 'volr', 'lowvol'),
                                                         ('tr5', 'tr8', 'tr10', 'tr12', 'tr15', 'tr20', 'tr25', 'h5', 'h10', 'h15', 'h20', 'h30', 'h40'),
                                                         (2, 3, 4, 5, 6), (0, 0.05, 0.08, 0.12), (0, 0.2, 0.3, 0.5), (100, 150)):
        out.append(dict(fam='event', sig=s_, rk=rk, ex=ex, stop=stop, tp=tp, n=n, mkt='none', topk=topk, wt='eq'))
    for lb, n, ma, stop, mk, fr, topk in itertools.product((20, 30, 40, 50, 60), (2, 3, 4, 5), (0, 40, 60, 80), (0, 0.15, 0.2, 0.25),
                                                        ('none', 'v1', 'm120'), ('w', 'm'), (100, 150)):
        out.append(dict(fam='rot', kind='mom', lb=lb, n=n, freq=fr, ma=ma, mkt=mk, topk=topk, wt='eq', cap=0, stop=stop))
    return out

def grid_r5():
    """第 5 輪：漲停家族分散化與變形（漲停家族在驗證期最一致）：連 2／連 3／5 天內 2 根 × 檔數 2～15 × 回落 12～20% × 停損 × 大盤濾網 × 季線／營收濾網"""
    out = []
    for s_, rk, ex, n, stop, mk, fma, frev, topk in itertools.product(('limitup_2', 'lu3', 'lu2in5'), ('mom120', 'volr', 'lowvol', 'liq'),
                                                                   ('tr12', 'tr15', 'tr18', 'tr20', 'ma20', 'ma40'), (2, 3, 4, 6, 8, 10, 15),
                                                                   (0, 0.08, 0.12), ('none', 'v1', 'm120'), (0, 60), (None, 0.0), (100, 150)):
        out.append(dict(fam='event', sig=s_, rk=rk, ex=ex, stop=stop, tp=0, n=n, mkt=mk, topk=topk, wt='eq', fma=fma, frev=frev, fmom=0))
    return out

def indrev(c):
    """族群營收輪動：每月第 9 個交易日，把每個族群的近三月營收年增取中位數，挑最高的 k 個族群，每族群買 m 檔（依 met：營收年增最高／成交值最大）"""
    S = _S(); T, N = S['Cf'].shape; ind = SP.industry(); y1, y3, h12 = revenue(); dd = days('m', 8); on = mkt(c['mkt'])
    mf = sma(c['ma']) if c['ma'] else None; W = np.zeros((T, N)); cur = np.zeros(N)
    for i in range(T):
        if i in dd:
            cur = np.zeros(N)
            if on[i]:
                ok = S['E'][i] & ~np.isnan(y3[i]); gs = {}
                for j in np.where(ok)[0]: gs.setdefault(ind[j], []).append(j)
                rk = sorted(((np.median(y3[i, js]), g) for g, js in gs.items() if len(js) >= 2), reverse=True)[:c['k']]
                for _, g in rk:
                    js = np.array(gs[g])
                    if mf is not None: js = js[S['Cf'][i, js] > mf[i, js]]
                    if not len(js): continue
                    key = y3[i, js] if c['pick'] == 'rev' else np.nan_to_num(S['T20'][i, js])
                    top = js[np.argsort(-key)[:c['m']]]; cur[top] = 1.0 / (c['k'] * c['m'])
        elif c['mkt'] != 'none' and not on[i]: cur = np.zeros(N)
        W[i] = cur
    return W
SP.FAM['indrev'] = indrev

def grid_r7():
    """第 7 輪新點子：成交值排名躍升、相對大盤強度創新高、漲停後等拉回、低位階＋營收、族群營收輪動"""
    out = []
    for s_, rk, ex, n, stop, mk, frev, topk in itertools.product(('tvjump_20', 'tvjump_40', 'rshi', 'rshi2', 'lupull', 'lowpos'), ('mom120', 'volr', 'liq'),
                                                              ('tr10', 'tr15', 'tr20', 'h10', 'h20', 'h40', 'ma20', 'ma60'), (2, 3, 5, 10), (0, 0.1),
                                                              ('none', 'v1'), (None, 0.0), (100, 150)):
        out.append(dict(fam='event', sig=s_, rk=rk, ex=ex, stop=stop, tp=0, n=n, mkt=mk, topk=topk, wt='eq', frev=frev))
    for k, m, pk, ma, mk, topk in itertools.product((1, 2, 3, 4), (1, 2, 3, 5), ('rev', 'liq'), (0, 20, 60), ('none', 'v1'), (100, 150)):
        out.append(dict(fam='indrev', k=k, m=m, pick=pk, ma=ma, mkt=mk, topk=topk, wt='eq'))
    return out

def grid_ideas():
    out = []
    for s, rk, ex, stop, tp, n, mk, topk in itertools.product(SIGS, ('volr', 'mom120', 'lowvol'), ('h5', 'h10', 'h20', 'h60', 'ma10', 'ma20', 'ma60', 'tr10', 'tr20'),
                                                            (0, 0.08), (0, 0.3), (3, 5, 10), ('none', 'v1'), (100, 150)):
        out.append(dict(fam='event', sig=s, rk=rk, ex=ex, stop=stop, tp=tp, n=n, mkt=mk, topk=topk, wt='eq'))
    for tr, pk, n, ex in itertools.product(('tx1_4', 'tx1_6', 'tx1_8', 'tx5_8', 'tx5_10', 'tx20_12', 'tx20_15', 'mr_145', 'mr_140', 'mr_135', 'mcut_8', 'mcut_12'),
                                         ('mom120', 'fall', 'liq', 'lowvol'), (3, 5, 10), ('h5', 'h10', 'h20', 'h40', 'h60', 'm20')):
        out.append(dict(fam='mevent', trig=tr, pick=pk, n=n, ex=ex, topk=100, wt='eq'))
    for th, m0, L in itertools.product(THEMES, range(1, 13), (1, 2, 3)):
        out.append(dict(fam='season', kind='theme', theme=th, m0=m0, L=L, topk=150, wt='eq'))
    for k, m, thr, minyr in itertools.product((1, 2, 3), (2, 3, 5), (0.0, 0.02, 0.04), (3, 5)):
        out.append(dict(fam='season', kind='wf', k=k, m=m, thr=thr, minyr=minyr, topk=150, wt='eq'))
    for n, after in itertools.product((5, 10, 15, 20), (0, 3, 5)):
        out.append(dict(fam='cal', kind='cny', n=n, after=after, topk=100, wt='eq'))
    for a, b in itertools.product((1, 3, 5), (1, 3, 5)):
        out.append(dict(fam='cal', kind='tom', a=a, b=b, topk=100, wt='eq'))
    for lb, k, m, mk, topk in itertools.product((20, 60, 120, 250), (1, 2, 3), (2, 3, 5), ('none', 'v1'), (100, 150)):
        out.append(dict(fam='indmom', lb=lb, k=k, m=m, mkt=mk, topk=topk, wt='eq'))
    for lb, n, tr, mk, topk in itertools.product((20, 60, 120), (5, 10, 15), (0, 1), ('none', 'v1'), (60, 100, 150)):
        out.append(dict(fam='lowvol', lb=lb, n=n, trend=tr, mkt=mk, topk=topk, wt='eq'))
    return out
