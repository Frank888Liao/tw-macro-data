"""逐筆交易檢查：把權重矩陣拆成一筆筆交易（開盤進、開盤出），看筆數、勝率、最大幾筆佔多少、拿掉最好 5 筆後還剩多少、滑價壓力測試
用法：python3 trades.py"""
import numpy as np, json, sfeng as E, space as SP, ideas as ID, sweep as SW
S = E.prep(E.load(), 150); SP.init(S); SW.S = S
O = E.ffill(S['O']); ds = S['dates']; i0 = ds.index('2016-01-04')
def trades(W):
    T, N = W.shape; out = []
    for j in range(N):
        w = W[:, j] > 0; i = i0
        while i < T - 1:
            if w[i] and (i == 0 or not w[i - 1]):
                k = i
                while k < T - 1 and w[k]: k += 1
                a, b = O[i + 1, j], O[min(k + 1, T - 1), j]
                if a > 0 and b > 0: out.append((ds[i + 1], S['codes'][j], b / a - 1, k - i))
                i = k
            i += 1
    return sorted(out)
def slip(W, s):
    old = E.COST; E.COST = old + s; r = E.run(S, W, 1.0, '2016-01-04', None); E.COST = old
    d2 = ds[i0:][:len(r['eq'])]; return SW.metrics(r['eq'], d2)
f = lambda m: ' | '.join(f"{k} {v[0]*100:5.1f}%／{v[1]*100:4.0f}%" for k, v in m.items())
cfgs = {'漲停2天 2檔 回落15% 停損12% 依120日漲幅': dict(fam='event', sig='limitup_2', rk='mom120', ex='tr15', stop=0.12, tp=0, n=2, mkt='none', topk=150, wt='eq'),
        '漲停2天 3檔 回落15% 依120日漲幅': dict(fam='event', sig='limitup_2', rk='mom120', ex='tr15', stop=0, tp=0, n=3, mkt='none', topk=150, wt='eq'),
        '漲停2天 3檔 回落10% 依120日漲幅': dict(fam='event', sig='limitup_2', rk='mom120', ex='tr10', stop=0, tp=0, n=3, mkt='none', topk=150, wt='eq'),
        '漲停2天 5檔 回落15%': dict(fam='event', sig='limitup_2', rk='mom120', ex='tr15', stop=0, tp=0, n=5, mkt='none', topk=150, wt='eq'),
        '漲停2天 10檔 回落15%': dict(fam='event', sig='limitup_2', rk='mom120', ex='tr15', stop=0, tp=0, n=10, mkt='none', topk=150, wt='eq'),
        '40日動能週輪動前3': dict(fam='rot', kind='mom', lb=40, n=3, freq='w', ma=60, mkt='none', topk=150, wt='eq', cap=0, stop=0.2),
        '跳空2% 量比5檔 停利30%': dict(fam='event', sig='gap_2', rk='volr', ex='ma60', stop=0, tp=0.3, n=5, mkt='none', topk=150, wt='eq')}
res = {}
for name, c in cfgs.items():
    W = SP.build(c); tr = trades(W); r = np.array([t[2] for t in tr])
    lg = np.log1p(r); top = np.sort(lg)[::-1]
    yrs = {}
    for t in tr: yrs.setdefault(t[0][:4], []).append(t[2])
    print(f"\n== {name}")
    print(f"  交易 {len(r)} 筆、勝率 {np.mean(r>0)*100:.0f}%、平均賺 {r[r>0].mean()*100:.1f}%、平均賠 {r[r<=0].mean()*100:.1f}%、平均持有 {np.mean([t[3] for t in tr]):.0f} 天")
    print(f"  最好 5 筆佔總對數報酬 {top[:5].sum()/lg.sum()*100:.0f}%、最好 10 筆 {top[:10].sum()/lg.sum()*100:.0f}%；最好 5 筆：", ', '.join(f"{t[0]} {t[1]} {t[2]*100:+.0f}%" for t in sorted(tr, key=lambda t: -t[2])[:5]))
    print('  每年筆數／勝率／平均：', ' '.join(f"{y}:{len(v)}筆{np.mean(np.array(v)>0)*100:.0f}%{np.mean(v)*100:+.1f}%" for y, v in sorted(yrs.items())))
    # 拿掉最好 5 筆：把那幾筆的權重設 0
    W2 = W.copy(); best = sorted(tr, key=lambda t: -t[2])[:5]
    for d, code, _, h in best:
        j = S['codes'].index(code); i = ds.index(d) - 1
        k = i
        while k < len(W2) and W2[k, j] > 0: W2[k, j] = 0; k += 1
    print('  原始              ', f(slip(W, 0)))
    print('  拿掉最好 5 筆      ', f(slip(W2, 0)))
    print('  滑價每邊多 0.5%    ', f(slip(W, 0.005)))
    print('  滑價每邊多 1%      ', f(slip(W, 0.01)))
    res[name] = dict(n=len(r), win=float(np.mean(r > 0)), top5=float(top[:5].sum() / lg.sum()))
