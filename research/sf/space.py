"""個股期策略參數空間：每一組 cfg（dict）→ 權重矩陣 W（第 i 天收盤決定、i+1 開盤成交）。
指標都快取，同一個行程裡重複用。"""
import numpy as np, datetime as dt, itertools
import sfeng as E

_S = None; _cache = {}; USE_FILL = True
def init(S):
    global _S; _S = S; _cache.clear()

def C(key, fn):
    if key not in _cache: _cache[key] = fn()
    return _cache[key]

def fill(i, j):
    """第 i 天收盤的訊號，實際成交價＝第 i+1 天開盤（2027-01-01 修正：停損、停利、高點回落都從成交價起算，不是訊號日收盤）。
    只在第 i+1 天以後的判斷才會用到，不會偷看未來。"""
    if not USE_FILL: return _S['Cf'][i, j]          # 只給拆解對照用
    O = C('Off', lambda: E.ffill(_S['O']))
    return O[i + 1, j] if i + 1 < len(O) and O[i + 1, j] > 0 else _S['Cf'][i, j]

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
                for j in top: cur[j] = 1.0 / n; ent[j] = fill(i, j)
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
                for j in pick(ok[np.argsort(-sc[i, ok])], n, cap, list(held)): held[j] = fill(i, j)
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
                if int(j) not in held: held[int(j)] = fill(i, j)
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
def nolock(W):
    """買不到的單：進場隔天一開盤就漲停（≥前收 9.5%）視為排不到，整筆放棄（保守）"""
    O = C('Off', lambda: E.ffill(_S['O'])); Cf = _S['Cf']; T = len(W)
    prev = np.vstack([np.zeros((1, W.shape[1])), W[:-1]]); en = np.argwhere((W > 0) & (prev == 0))
    for i, j in en:
        if i + 1 < T and O[i + 1, j] >= Cf[i, j] * 1.095:
            k = i
            while k < T and W[k, j] > 0: W[k, j] = 0; k += 1
    return W

NOSELL_LOG = {}

def nosell(W, prio=None, limit=None):
    """賣不掉與總額度控制（2027-01-01 第三輪修正，GPT P0-01）。逐日處理，規則：
    1. 要出場或減碼的部位，若隔天整天鎖跌停（最高＝最低、≤ 前收 91.5%）或停牌 → 賣不掉，維持前一天的權重（優先佔用額度）。
    2. 額度上限＝策略設定的配置上限 limit（例如最多 2 檔、每檔 50% → 100%；設定只用 40% → 40%）；
       沒給就用這個策略整段期間實際出現過的最大總權重。不再一律放寬到 100%。
    3. 新倉與加碼（權重比前一天高）一起受上限限制；超過時依排名從低到高削減：
       新倉整筆放棄（和 nolock 一樣保守），加碼只削到前一天的水準。排名用 prio（數字大＝優先；
       沒有就全部同分），同分用股票代號排序 → 股票清單怎麼排列都不影響結果。
    4. 鎖住的部位本身就超過上限＝「被動超限」：當天禁止任何新倉與加碼，並記錄。
    5. 進場那天停牌（沒開盤）：買不到，整筆放棄。
    紀錄放在 NOSELL_LOG：stuck（賣不掉多抱的天數）、cancel_new（放棄的新倉）、cut_add（削減的加碼）、passive（被動超限天數）。"""
    O, H, L = _S['O'], _S['H'], _S['L']; Cf = _S['Cf']; T, N = W.shape
    codes = _S.get('codes') or [str(j) for j in range(N)]
    W0 = W.copy()
    if limit is not None:
        cap = np.full(T, float(limit)); src = f'策略設定 {float(limit):g}'
    else:   # 第四輪（GPT P1-07）：不得用整段歷史的最大權重 → 改用「截至當天出現過的最大總權重」，並標示未設定
        cap = np.maximum.accumulate(W0.sum(1)); src = '未設定：用截至當天出現過的最大總權重（不看未來）'
    log = {'stuck': 0, 'cancel_new': 0, 'cut_add': 0, 'passive': 0, 'events': []}
    prev = np.vstack([np.zeros((1, N)), W[:-1]])
    for i, j in np.argwhere((W > 0) & (prev == 0)):     # 進場日停牌
        if i + 1 < T and np.isnan(O[i + 1, j]):
            k = i
            while k < T and W[k, j] > 0: W[k, j] = 0; k += 1
    for i in range(1, T - 1):
        t = i + 1
        locked = np.isnan(O[t]) | ((H[t] == L[t]) & (H[t] <= Cf[i] * 0.915))
        dec = np.where((W[i] < W[i - 1] - 1e-12) & locked)[0]
        for j in dec:                                     # 賣不掉：維持前一天權重
            W[i, j] = W[i - 1, j]; log['stuck'] += 1
        inc = [j for j in np.where(W[i] > W[i - 1] + 1e-12)[0]]
        if not inc: continue
        base = np.minimum(W[i], W[i - 1]).sum()            # 不加碼時的權重（含賣不掉的）
        if base > cap[i] + 1e-9:
            log['passive'] += 1; log['events'].append((i, '被動超限', round(float(base), 4)))
        room = cap[i] - base
        key = lambda j: (-(prio[i, j] if prio is not None and np.isfinite(prio[i, j]) else 0.0), codes[j])
        for j in sorted(inc, key=key):                    # 排名高的先拿額度
            want = W[i, j] - W[i - 1, j]
            if want <= room + 1e-12:
                room -= want; continue
            if W[i - 1, j] == 0:                          # 新倉：整筆放棄
                k = i
                while k < T and W[k, j] > 0: W[k, j] = 0; k += 1
                log['cancel_new'] += 1; log['events'].append((i, '放棄新倉', codes[j]))
            else:                                         # 加碼：削到前一天水準（若還有零頭額度就給零頭）
                W[i, j] = W[i - 1, j] + max(room, 0.0); room = 0.0
                log['cut_add'] += 1; log['events'].append((i, '削減加碼', codes[j]))
    NOSELL_LOG.clear(); NOSELL_LOG.update(log); NOSELL_LOG['limit_source'] = src
    return W

def limit_of(c):
    """策略設定的配置上限：等權 n 檔的家族每檔 1/n → 合計最多 1；設定裡有 cap_total 就用它"""
    if 'cap_total' in c: return float(c['cap_total'])
    return 1.0 if c.get('n') else None

def prio_of(c):
    """各策略家族的排名（數字大＝優先），給 nosell／run_lots 決定誰先拿額度"""
    try:
        if c['fam'] == 'event':
            import ideas as ID
            return np.nan_to_num(ID.rank_score(c['rk']), nan=-1e9)
        if c['fam'] == 'rev':
            y1, y3, _ = revenue(); return np.nan_to_num(y1 if c['met'] == 'yoy1' else y3, nan=-1e9)
        if c['fam'] == 'rot':
            return np.nan_to_num(score(c['kind'], c['lb']), nan=-1e9)
        if c['fam'] == 'trend':
            return np.nan_to_num(score(c['rk'], c['rlb']), nan=-1e9)
    except Exception:  # noqa  拿不到排名就全部同分（用代號排序）
        return None
    return None

def build(c):
    W = FAM[c['fam']](c)
    if c.get('fill', 'skip') == 'skip': W = nolock(W)
    if c.get('nosell', 1): W = nosell(W, prio_of(c), limit_of(c))
    return reweight(W, c.get('wt', 'eq'))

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

# ---------------- 追加：系統性大跌後買進、營收爆發 ----------------
def crash(c):
    """大盤觸發：單日跌 ≥x（trig=('d',x)）或 5 日跌 ≥x（('w',x)）→ 隔天開盤買 n 檔；
    挑法 pick：mom120（之前最強）、fall5（這 5 天跌最多）、liq（成交值最大）、hi250（離一年高點最近）；
    出場 ex：持有 h 天（'h10'）或大盤收盤站回 20 日線（'m20'，最多 60 天）。觸發期間再觸發不重複買。"""
    Cf = _S['Cf']; T, N = Cf.shape; tx = _S['TXC']; kind, x = c['tk'], c['tx']; n = c['n']
    pk = {'mom120': lambda: mom(120), 'fall5': lambda: -mom(5), 'liq': lambda: np.nan_to_num(_S['T20']), 'hi250': lambda: hi(250)}[c['pick']]()
    m20 = E.sma(tx.reshape(-1, 1), 20).ravel(); W = np.zeros((T, N)); held = None; d0 = 0
    for i in range(5, T):
        if held is not None:
            ex = c['ex']; age = i - d0
            if (ex[0] == 'h' and age >= int(ex[1:])) or (ex == 'm20' and (tx[i] > m20[i] or age >= 60)): held = None
        if held is None:
            hit = (tx[i] / tx[i - 1] - 1 <= -x) if kind == 'd' else (tx[i] / tx[i - 5] - 1 <= -x)
            if hit:
                ok = np.where(_S['E'][i] & ~np.isnan(pk[i]))[0]
                held = ok[np.argsort(-pk[i, ok])[:n]]; d0 = i
        if held is not None and len(held): W[i, held] = 1.0 / n
    return W

def revenue():
    """每月營收：回傳 (yoy1, yoy3, hi12) 三個矩陣，以「次月 11 日」當作可用日（保守）"""
    def f():
        import csv, os, datetime as dtm
        ds = _S['dates']; T, N = _S['Cf'].shape; ix = {d: i for i, d in enumerate(ds)}
        y1 = np.full((T, N), np.nan); y3 = y1.copy(); h12 = y1.copy()
        for j, code in enumerate(_S['codes']):
            p = os.path.join(E.D, 'revenue', code + '.csv')
            if not os.path.exists(p): continue
            rs = sorted(((int(r['revenue_year']), int(r['revenue_month']), float(r['revenue'] or 0)) for r in csv.DictReader(open(p))), key=lambda t: t[:2])
            mp = {(a, b): v for a, b, v in rs}
            for a, b, v in rs:
                if v <= 0: continue
                ny, nm = (a + (b == 12), b % 12 + 1); avail = f'{ny:04d}-{nm:02d}-11'
                k = next((i for i in range(len(ds)) if ds[i] >= avail), None) if False else None
                p1 = mp.get((a - 1, b))
                yo1 = v / p1 - 1 if p1 else np.nan
                last3 = [mp.get(((a * 12 + b - 1 - t) // 12, (a * 12 + b - 1 - t) % 12 + 1)) for t in range(3)]
                prev3 = [mp.get(((a * 12 + b - 13 - t) // 12, (a * 12 + b - 13 - t) % 12 + 1)) for t in range(3)]
                yo3 = sum(last3) / sum(prev3) - 1 if all(last3) and all(prev3) else np.nan
                prev12 = [mp.get(((a * 12 + b - 2 - t) // 12, (a * 12 + b - 2 - t) % 12 + 1)) for t in range(11)]
                hh = 1.0 if all(prev12) and v > max(prev12) else 0.0
                # 找可用日的索引
                lo, hi_ = 0, len(ds)
                while lo < hi_:
                    mid = (lo + hi_) // 2
                    if ds[mid] < avail: lo = mid + 1
                    else: hi_ = mid
                if lo < T: y1[lo, j] = yo1; y3[lo, j] = yo3; h12[lo, j] = hh
        ff = E.ffill
        return ff(y1), ff(y3), ff(h12)
    return C('rev', f)

def rev(c):
    """營收爆發：每月第 9 個交易日（營收都公布後）挑 營收年增（yoy1 單月／yoy3 近三月）> thr 的，
    nh=1 再要求單月營收創 12 個月新高、ma>0 要求股價 > ma 日線；依年增率排前 n 名等權持有到下個月"""
    Cf = _S['Cf']; T, N = Cf.shape; y1, y3, h12 = revenue(); met = y1 if c['met'] == 'yoy1' else y3
    dd = days('m', 8); mf = sma(c['ma']) if c['ma'] else None; on = mkt(c['mkt']); n = c['n']; stop = c.get('stop', 0); cap = c.get('cap', 0)
    W = np.zeros((T, N)); cur = np.zeros(N); ent = {}
    for i in range(T):
        if i in dd:
            cur = np.zeros(N); ent = {}
            if on[i]:
                ok = _S['E'][i] & ~np.isnan(met[i]) & (met[i] > c['thr'])
                if c['nh']: ok &= h12[i] == 1
                if mf is not None: ok &= Cf[i] > mf[i]
                idx = np.where(ok)[0]
                for j in pick(idx[np.argsort(-met[i, idx])], n, cap): cur[j] = 1.0 / n; ent[j] = fill(i, j)
        elif c['mkt'] != 'none' and not on[i]: cur = np.zeros(N); ent = {}
        elif stop and ent:
            for j in list(ent):
                if Cf[i, j] < ent[j] * (1 - stop): cur[j] = 0; del ent[j]
        W[i] = cur
    return W

FAM.update({'crash': crash, 'rev': rev})

def grid_extra():
    out = []
    for trig, pk, n, ex in itertools.product((('d', 0.04), ('d', 0.05), ('d', 0.07), ('w', 0.06), ('w', 0.08), ('w', 0.10)),
                                            ('mom120', 'fall5', 'liq', 'hi250'), (3, 5, 10), ('h5', 'h10', 'h20', 'h40', 'm20')):
        for topk in (60, 100, 150):
            out.append(dict(fam='crash', tk=trig[0], tx=trig[1], pick=pk, n=n, ex=ex, topk=topk, wt='eq'))
    for met, thr, nh, ma, n, mk in itertools.product(('yoy1', 'yoy3'), (0.2, 0.5, 1.0), (0, 1), (0, 20, 60), (3, 5, 10, 15), ('none', 'v1')):
        for topk in (60, 100, 150):
            for wt in ('eq', 'iv'):
                for stop in (0, 0.1):
                    for cap in (0, 2):
                        out.append(dict(fam='rev', met=met, thr=thr, nh=nh, ma=ma, n=n, mkt=mk, topk=topk, wt=wt, stop=stop, cap=cap))
    return out
