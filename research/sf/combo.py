"""第 6 輪：組合與風險控管
- 幾個不同類型的策略各分一份資金（權重矩陣平均）或依過去 60 日波動倒數分配
- 波動目標：依過去 20 日組合波動，把曝險調到年化 25%／35%（上限 2 倍）
- 槓桿 1.5／2 倍（個股期保證金約 13.5～24%，2 倍名目約需 27～48% 權益當保證金）
- 20 萬整數口（run_lots）
用法：python3 combo.py"""
import numpy as np, json, sfeng as E, space as SP, ideas as ID, sweep as SW, strat as St
S = E.prep(E.load(), 150); SP.init(S); SW.S = S
ds = S['dates']; i0 = ds.index('2016-01-04')
C = {
 'A 漲停2天3檔回落15%': dict(fam='event', sig='limitup_2', rk='mom120', ex='tr15', stop=0, tp=0, n=3, mkt='none', topk=150, wt='eq'),
 'A2 漲停2天2檔回落15%+營收>0': dict(fam='event', sig='limitup_2', rk='mom120', ex='tr15', stop=0, tp=0, n=2, mkt='none', topk=150, wt='eq', frev=0.0),
 'A10 漲停2天10檔回落15%': dict(fam='event', sig='limitup_2', rk='mom120', ex='tr15', stop=0, tp=0, n=10, mkt='none', topk=150, wt='eq'),
 'G 跳空2%量比5檔': dict(fam='event', sig='gap_2', rk='volr', ex='ma60', stop=0, tp=0.3, n=5, mkt='none', topk=150, wt='eq'),
 'R 營收>20%+月線+v1 5檔': dict(fam='rev', met='yoy1', thr=0.2, nh=0, ma=20, n=5, mkt='v1', topk=150, wt='eq', stop=0.1, cap=0),
 'B 一年新高爆量10檔': dict(fam='brk', hi=250, vm=2.0, ex=20, n=10, stop=0, mkt='none', topk=150, wt='eq'),
}
W = {k: SP.build(c) for k, c in C.items()}
def ev(Wm, lev=1.0):
    r = E.run(S, Wm, lev, '2016-01-04', None); m = SW.metrics(r['eq'], ds[i0:][:len(r['eq'])]); return m, r
f = lambda m: ' | '.join(f"{k} {v[0]*100:5.1f}%／{v[1]*100:4.0f}%" for k, v in m.items())
rets = {}
print('單一策略（1 倍）')
for k, w in W.items():
    m, r = ev(w); rets[k] = r['eq'][1:] / r['eq'][:-1] - 1; print(f"  {k:28s}", f(m), f"曝險 {r['expo']:.2f}")
ks = list(W)
print('\n相關係數（日報酬）')
R = np.array([rets[k] for k in ks]); cc = np.corrcoef(R)
for i, k in enumerate(ks): print(f"  {k[:10]:10s}", ' '.join(f"{cc[i,j]:5.2f}" for j in range(len(ks))))
def combo(names, how='eq'):
    if how == 'eq': return sum(W[k] for k in names) / len(names)
    # 依過去 60 日波動倒數：每天重算各策略權重
    T = len(ds); out = np.zeros_like(W[names[0]]); vol = {}
    for k in names:
        rr = np.zeros(T); rr[i0 + 1:i0 + 1 + len(rets[k])] = rets[k]
        v = np.array([rr[max(0, t - 60):t].std() if t > 20 else np.nan for t in range(T)]); vol[k] = v
    for t in range(T):
        iv = np.array([1 / vol[k][t] if vol[k][t] and vol[k][t] > 0 else np.nan for k in names])
        if np.isnan(iv).all(): wts = np.ones(len(names)) / len(names)
        else: iv = np.nan_to_num(iv, nan=np.nanmean(iv)); wts = iv / iv.sum()
        out[t] = sum(wts[i] * W[k][t] for i, k in enumerate(names))
    return out
def voltarget(Wm, tgt):
    m, r = ev(Wm); rr = r['eq'][1:] / r['eq'][:-1] - 1; T = len(ds); sc = np.ones(T)
    for t in range(i0 + 21, i0 + len(rr)):
        v = rr[t - i0 - 20:t - i0].std() * np.sqrt(245)
        sc[t] = min(2.0, tgt / v) if v > 0 else 1
    return Wm * sc[:, None]
print('\n組合')
combos = {'A+G+R': ['A 漲停2天3檔回落15%', 'G 跳空2%量比5檔', 'R 營收>20%+月線+v1 5檔'],
          'A+G+R+B': ['A 漲停2天3檔回落15%', 'G 跳空2%量比5檔', 'R 營收>20%+月線+v1 5檔', 'B 一年新高爆量10檔'],
          'A+R': ['A 漲停2天3檔回落15%', 'R 營收>20%+月線+v1 5檔'],
          'A+G': ['A 漲停2天3檔回落15%', 'G 跳空2%量比5檔'],
          'A2+G+R': ['A2 漲停2天2檔回落15%+營收>0', 'G 跳空2%量比5檔', 'R 營收>20%+月線+v1 5檔']}
out = {}
for name, ns in combos.items():
    for how in ('eq', 'iv'):
        Wc = combo(ns, how); m, r = ev(Wc); out[f'{name} {how}'] = m
        print(f"  {name:10s} {'等分' if how=='eq' else '波動倒數'}  ", f(m), f"曝險 {r['expo']:.2f}")
best = combo(combos['A+G+R'], 'eq')
print('\nA+G+R 等分：槓桿與波動目標')
for lev in (1.5, 2.0):
    m, r = ev(best, lev); print(f"  槓桿 {lev}           ", f(m))
for tgt in (0.25, 0.35):
    m, r = ev(voltarget(best, tgt)); print(f"  波動目標 {int(tgt*100)}%       ", f(m), f"平均曝險 {r['expo']:.2f}")
print('\n20 萬整數口（有小型個股期用 100 股）')
for name, Wm in (('A 漲停2天3檔', W['A 漲停2天3檔回落15%']), ('A2 漲停2天2檔+營收', W['A2 漲停2天2檔回落15%+營收>0']), ('A+G+R 等分', best), ('A+R 等分', combo(combos['A+R']))):
    l = [E.run_lots(S, Wm, d0=a, d1=b) for a, b in (('2016-01-04', '2020-12-31'), ('2021-01-01', '2024-12-31'), ('2025-01-01', None))]
    print(f"  {name:16s}", ' | '.join(f"{k} {x['cagr']*100:5.1f}%／{x['mdd']*100:4.0f}%（買到{x['fill']*100:3.0f}%）" for k, x in zip(('P1', 'P2', 'H'), l)))
