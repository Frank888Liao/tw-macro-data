"""多空對沖試算：策略報酬 − β × 大盤報酬（β 用過去 60 日估、每週更新；放空台指成本每年約 0.3%＋轉倉）
用法：python3 hedge.py"""
import numpy as np, sfeng as E, space as SP, ideas as ID, sweep as SW
S = E.prep(E.load(), 150); SP.init(S); SW.S = S
TXO = S['TXO']; tr = np.zeros(len(TXO)); tr[:-1] = TXO[1:] / TXO[:-1] - 1
i0 = S['dates'].index('2016-01-04')
def show(name, eq):
    ds = S['dates'][i0:][:len(eq)]; m = SW.metrics(eq, ds)
    print(f"  {name:10s} " + ' | '.join(f"{k} {v[0]*100:5.1f}%／{v[1]*100:4.0f}%" for k, v in m.items()))
cfgs = {'連2天漲停 回落10%': dict(fam='event', sig='limitup_2', rk='mom120', ex='tr10', stop=0, tp=0, n=3, mkt='none', topk=150, wt='eq'),
        '40日動能週輪動前3': dict(fam='rot', kind='mom', lb=40, n=3, freq='w', ma=60, mkt='none', topk=150, wt='eq', cap=0, stop=0.2),
        '跳空2%量比5檔': dict(fam='event', sig='gap_2', rk='volr', ex='ma60', stop=0, tp=0.3, n=5, mkt='none', topk=150, wt='eq'),
        '營收>20%+v1': dict(fam='rev', met='yoy1', thr=0.2, nh=0, ma=20, n=5, mkt='v1', topk=150, wt='eq', stop=0.1, cap=0)}
for name, c in cfgs.items():
    W = SP.build(c); r = E.run(S, W, 1.0, '2016-01-04', None); eq = r['eq']; sr = eq[1:] / eq[:-1] - 1
    expo = np.abs(W[i0:i0 + len(sr)]).sum(1)
    m = tr[i0 + 1:i0 + 1 + len(sr)]
    print(name)
    show('只做多', eq)
    for hb in ('beta60', 'full'):
        h = np.zeros(len(sr))
        for t in range(60, len(sr)):
            if hb == 'full': h[t] = expo[t]
            else:
                x, y = m[t - 60:t], sr[t - 60:t]; b = np.cov(y, x)[0, 1] / max(x.var(), 1e-12); h[t] = np.clip(b, 0, 2) * (expo[t] > 0)
        hr = sr - h * m - h * 0.003 / 245
        show('對沖' + ('β' if hb == 'beta60' else '全額'), np.concatenate([[1], np.cumprod(1 + hr)]))
