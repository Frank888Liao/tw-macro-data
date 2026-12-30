"""個股期策略參數空間：每一組 cfg（dict）→ 權重矩陣 W（第 i 天收盤決定、i+1 開盤成交）。
指標都快取，同一個行程裡重複用。"""
import numpy as np, datetime as dt, itertools
import sfeng as E

_S = None; _cache = {}
def init(S):
    global _S; _S = S; _cache.clear()

def C(key, fn):
    if key not in _cache: _cache[key] = fn()
    return _cache[key]

def sma(n): return C(('sma', n), lambda: E.sma(_S['Cf'], n))
def vsma(n): return C(('vsma', n), lambda: E.sma(np.nan_to_num(_S['V']), n))
def mom(lb):
    def f():
        c = _S['Cf']; s = np.full_like(c, np.nan); s[lb:] = c[lb:] / c[:-lb] - 1; return s
    return C(('mom', lb), f)
def mom_skip(lb):
    def f():
        c = _S['Cf']; s = np.full_like(c, np.nan)
        if lb > 20: s[lb:] = c[lb - 20:-20] / c[:-lb] - 1
        return s
    return C(('momskip', lb), f)
def rets():
    def f():
        c = _S['Cf']; r = np.full_like(c, np.nan); r[1:] = c[1:] / c[:-1] - 1; return r
    return C('rets', f)
def vol(lb):
    def f():
        r = np.nan_to_num(rets()); cs = np.cumsum(r, 0); cs2 = np.cumsum(r * r, 0); out = np.full_like(r, np.nan)
        s1 = cs[lb:] - cs[:-lb]; s2 = cs2[lb:] - cs2[:-lb]
        out[lb:] = np.sqrt(np.maximum(s2 / lb - (s1 / lb) ** 2, 0)); return out
    return C(('vol', lb), f)
def ramom(lb): return C(('ramom', lb), lambda: mom(lb) / np.where(vol(lb) > 0, vol(lb), np.nan))
def rollmax(n):
    def f():
        c = _S['Cf']; T = len(c); out = np.full_like(c, np.nan)
        # 單調佇列太慢寫在 python；用分塊：每 n 天的 sparse 方式
        from numpy.lib.stride_tricks import sliding_window_view
        cc = np.where(np.isnan(c), -np.inf, c)
        w = sliding_window_view(cc, n, axis=0).max(axis=-1)   # w[k] = max(c[k:k+n])
        out[n - 1:] = w; out[np.isinf(out)] = np.nan; return out
    return C(('rmax', n), f)
def hi(n): return C(('hi', n), lambda: _S['Cf'] / rollmax(n))
def madist(n): return C(('madist', n), lambda: _S['Cf'] / sma(n) - 1)
def rsi2():
    def f():
        r = np.nan_to_num(rets()); up = np.maximum(r, 0); dn = np.maximum(-r, 0); T = len(r)
        au = np.zeros_like(r); ad = np.zeros_like(r)
        for i in range(1, T): au[i] = (au[i - 1] + up[i]) / 2; ad[i] = (ad[i - 1] + dn[i]) / 2
        return 100 * au / np.where(au + ad > 0, au + ad, np.nan)
    return C('rsi2', f)

def score(kind, lb):
    return {'mom': mom, 'momskip': mom_skip, 'ramom': ramom, 'hi': hi, 'madist': madist}[kind](lb)

def mkt(name):
    def f():
        if name == 'none': return np.ones(len(_S['dates']), bool)
        ma, buf = {'v1': (60, 0.02), 'm120': (120, 0.02), 'm20': (20, 0.0), 'm200': (200, 0.02)}[name]
        c = _S['TXC']; m = E.sma(c.reshape(-1, 1), ma).ravel(); on = np.zeros(len(c), bool); st = False
        for i in range(len(c)):
            if np.isnan(m[i]): continue
            if not st and c[i] > m[i]: st = True
            elif st and c[i] < m[i] * (1 - buf): st = False
            on[i] = st
        return on
    return C(('mkt', name), f)

def days(freq, offset=0):
    def f():
        ds = _S['dates']; out = set()
        if freq == 'm':
            m = None; k = 0
            for i, d in enumerate(ds):
                if d[:7] != m: m = d[:7]; k = 0
                if k == offset: out.add(i)
                k += 1
        elif freq == 'w':
            prev = None
            for i, d in enumerate(ds):
                w = dt.date.fromisoformat(d).isocalendar()[:2]
                if w != prev: out.add(i); prev = w
        else: out = set(range(len(ds)))
        return out
    return C(('days', freq, offset), f)

# ---------------- 共用 ----------------
def industry():
    def f():
        import json, os
        m = json.load(open(os.path.join(E.D, 'industry.json'), encoding='utf-8'))
        lab = {}; out = np.zeros(len(_S['codes']), int)
        for j, c in enumerate(_S['codes']): out[j] = lab.setdefault(m.get(c, c), len(lab))
        return out
    return C('ind', f)

def pick(order, n, cap, held=()):
    """依序挑到 n 檔；cap>0 時同產業最多 cap 檔（含已持有）"""
    if not cap: return [int(j) for j in order[:n - len(held)]] if n > len(held) else []
    ind = industry(); cnt = {}
    for j in held: cnt[ind[j]] = cnt.get(ind[j], 0) + 1
    out = []
    for j in order:
        if len(out) + len(held) >= n: break
        if cnt.get(ind[j], 0) >= cap: continue
        cnt[ind[j]] = cnt.get(ind[j], 0) + 1; out.append(int(j))
    return out

def reweight(W, how):
    if how != 'iv': return W
    v = vol(60); W2 = W.copy()
    for i in np.where((W > 0).any(1))[0]:
        j = np.where(W[i] > 0)[0]; tot = W[i, j].sum(); iv = 1 / np.where(v[i, j] > 0, v[i, j], np.nan)
        if np.isnan(iv).all(): continue
        iv = np.nan_to_num(iv, nan=np.nanmean(iv)); W2[i, j] = tot * iv / iv.sum()
    return W2

# ---------------- 策略家族 ----------------
def rot(c):
    Cf = _S['Cf']; T, N = Cf.shape; sc = score(c['kind'], c['lb']); dd = days(c['freq'], c.get('off', 0))
    mf = sma(c['ma']) if c['ma'] else None; on = mkt(c['mkt']); n = c['n']; cap = c.get('cap', 0); stop = c.get('stop', 0)
    W = np.zeros((T, N)); cur = np.zeros(N); ent = {}
    for i in range(T):
        if i in dd:
            cur = np.zeros(N); ent = {}
            if on[i]:
                ok = _S['E'][i] & ~np.isnan(sc[i])
                if mf is not None: ok &= Cf[i] > mf[i]
                idx = np.where(ok)[0]; top = pick(idx[np.argsort(-sc[i, idx])], n, cap)
                for j in top: cur[j] = 1.0 / n; ent[j] = Cf[i, j]
        elif c['mkt'] != 'none' and not on[i]: cur = np.zeros(N); ent = {}   # 大盤轉弱就出場，不等換股日
        elif stop and ent:
            for j in list(ent):
                if Cf[i, j] < ent[j] * (1 - stop): cur[j] = 0; del ent[j]
        W[i] = cur
    return W

def trend(c):
    Cf = _S['Cf']; T, N = Cf.shape; m = sma(c['ma']); sc = score(c['rk'], c['rlb']); on = mkt(c['mkt']); n = c['n']; buf = c['buf']
    cap = c.get('cap', 0); stop = c.get('stop', 0)
    W = np.zeros((T, N)); held = {}
    for i in range(T):
        if not on[i]: held = {}; continue
        mi = m[i]
        held = {j: e for j, e in held.items() if Cf[i, j] >= mi[j] * (1 - buf) and (not stop or Cf[i, j] >= e * (1 - stop))}
        if len(held) < n:
            ok = np.where(_S['E'][i] & (Cf[i] > mi) & ~np.isnan(sc[i]))[0]
            ok = np.array([j for j in ok if j not in held], int)
            if len(ok):
                for j in pick(ok[np.argsort(-sc[i, ok])], n, cap, list(held)): held[j] = Cf[i, j]
        for j in held: W[i, j] = 1.0 / n
    return W

def brk(c):
    Cf = _S['Cf']; V = np.nan_to_num(_S['V']); T, N = Cf.shape; m = sma(c['ex']); va = vsma(20); rm = rollmax(c['hi'])
    on = mkt(c['mkt']); n = c['n']; stop = c['stop']; W = np.zeros((T, N)); held = {}
    for i in range(c['hi'] + 1, T):
        if not on[i]: held = {}; continue
        held = {j: e for j, e in held.items() if Cf[i, j] >= m[i, j] and (not stop or Cf[i, j] > e * (1 - stop))}
        if len(held) < n:
            prevmax = rm[i - 1]
            ok = np.where(_S['E'][i] & (Cf[i] > prevmax) & (V[i] > c['vm'] * va[i - 1]))[0]
            for j in ok[np.argsort(-(V[i, ok] / np.maximum(va[i - 1, ok], 1)))]:
                if len(held) >= n: break
                if int(j) not in held: held[int(j)] = Cf[i, j]
        for j in held: W[i, j] = 1.0 / n
    return W

def dip(c):
    """均值回歸：趨勢中拉回。條件：收盤 > 長均線（long=0 表示不要求）且收盤 < 20 日線×(1−k)（或 RSI2 < k，k<1 時用乖離、k≥1 用 RSI2）；
    出場：收盤回到 20 日線之上（ex='ma20'）/ 5 日線（'ma5'）/ 持有 h 天（'h5','h10'）/ 跌破長均線×(1−8%)"""
    Cf = _S['Cf']; T, N = Cf.shape; m20 = sma(20); m5 = sma(5); ml = sma(c['long']) if c['long'] else None
    r2 = rsi2() if c['k'] >= 1 else None; on = mkt(c['mkt']); n = c['n']; W = np.zeros((T, N)); held = {}
    for i in range(T):
        if c['mkt'] != 'none' and not on[i]: held = {}; continue
        keep = {}
        for j, d0 in held.items():
            x = Cf[i, j]
            if ml is not None and x < ml[i, j] * 0.92: continue
            if c['ex'] == 'ma20' and x > m20[i, j]: continue
            if c['ex'] == 'ma5' and x > m5[i, j]: continue
            if c['ex'][0] == 'h' and i - d0 >= int(c['ex'][1:]): continue
            keep[j] = d0
        held = keep
        if len(held) < n:
            ok = _S['E'][i] & ~np.isnan(m20[i])
            if ml is not None: ok &= Cf[i] > ml[i]
            if r2 is not None: ok &= r2[i] < c['k']; key = r2[i]
            else: ok &= Cf[i] < m20[i] * (1 - c['k']); key = Cf[i] / m20[i]
            idx = np.where(ok)[0]
            for j in idx[np.argsort(key[idx])]:
                if len(held) >= n: break
                if int(j) not in held: held[int(j)] = i
        for j in held: W[i, j] = 1.0 / n
    return W

FAM = {'rot': rot, 'trend': trend, 'brk': brk, 'dip': dip}
def build(c): return reweight(FAM[c['fam']](c), c.get('wt', 'eq'))

def grid():
    out = []
    for kind, lbs in (('mom', (20, 40, 60, 90, 120, 180, 250)), ('momskip', (60, 90, 120, 180, 250)), ('ramom', (20, 60, 120, 250)),
                      ('hi', (60, 120, 250)), ('madist', (20, 60, 120))):
        for lb, n, fr, ma, mk in itertools.product(lbs, (2, 3, 5, 8, 10, 15), ('m', 'w'), (0, 20, 60), ('none', 'v1', 'm120', 'm20')):
            out.append(dict(fam='rot', kind=kind, lb=lb, n=n, freq=fr, ma=ma, mkt=mk))
    for ma, buf, n, (rk, rlb), mk in itertools.product((20, 40, 60, 80, 120, 200), (0, 0.02, 0.04, 0.06), (2, 3, 5, 8, 10),
                                                      (('mom', 60), ('mom', 120), ('mom', 250), ('hi', 250), ('ramom', 120)), ('none', 'v1', 'm120')):
        out.append(dict(fam='trend', ma=ma, buf=buf, n=n, rk=rk, rlb=rlb, mkt=mk))
    for h, vm, ex, n, stop, mk in itertools.product((20, 60, 120, 250), (1.0, 1.5, 2.0, 3.0), (10, 20, 40, 60), (3, 5, 10, 15), (0, 0.1), ('none', 'v1')):
        out.append(dict(fam='brk', hi=h, vm=vm, ex=ex, n=n, stop=stop, mkt=mk))
    for long, k, ex, n, mk in itertools.product((0, 60, 120), (0.04, 0.06, 0.08, 0.12, 5, 10), ('ma20', 'ma5', 'h5', 'h10'), (3, 5, 10), ('none', 'v1')):
        out.append(dict(fam='dip', long=long, k=k, ex=ex, n=n, mkt=mk))
    return out

def grid_big():
    """第一階段：基本格子 × 股票池前 60／100／150 名 × 等權／波動倒數加權 ×（rot、trend 再 × 同產業上限 0／2 × 停損 0／10%／20%）"""
    out = []
    for c in grid():
        for topk in (60, 100, 150):
            for wt in ('eq', 'iv'):
                if c['fam'] in ('rot', 'trend'):
                    for cap in (0, 2):
                        for stop in (0, 0.1, 0.2):
                            out.append(dict(c, topk=topk, wt=wt, cap=cap, stop=stop))
                else:
                    out.append(dict(c, topk=topk, wt=wt))
    return out

def key(c): return '|'.join(f'{k}={c[k]}' for k in sorted(c))
