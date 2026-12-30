"""彙整掃描結果＋第二階段穩健性檢查
用法：python3 agg.py <shard 結果資料夾> <輸出資料夾>
步驟：
 1. 讀所有 shard，和等權持有比：超額＝年化 − 等權年化；分數＝min(P1 超額, P2 超額)；另算風險調整分數＝min(年化/|回撤|)
 2. 鄰近參數：同家族只差一個參數一格的組合，取分數中位數 → 穩健分數＝min(自己, 鄰居中位)
 3. 前 N 名重跑：隨機抽一半股票池 ×16、成本加倍、換股日偏移（月換股）→ 最終分數取最差
 4. 保留驗證期 H（2025 起）只報告，不參與挑選；20 萬整數口版本；前幾名兩兩組合
"""
import sys, os, json, glob, numpy as np, time
from multiprocessing import Pool
import sfeng as E, space as SP, sweep as SW, ideas as ID

SRC, OUT = sys.argv[1], sys.argv[2]
TOPN = int(os.environ.get('TOPN', 300))
os.makedirs(OUT, exist_ok=True)
bench = json.load(open(glob.glob(os.path.join(SRC, '**', 'bench.json'), recursive=True)[0]))['ew']
rows = []
for f in glob.glob(os.path.join(SRC, '**', 'shard_*.jsonl'), recursive=True):
    for l in open(f):
        r = json.loads(l)
        if 'err' in r or 'P1' not in r['m'] or 'P2' not in r['m']: continue
        rows.append(r)
print('讀到', len(rows), '組', flush=True)
EW1, EW2 = bench['P1'][0], bench['P2'][0]
def sc(m): return min(m['P1'][0] - EW1, m['P2'][0] - EW2)
def rsc(m): return min(m['P1'][0] / max(-m['P1'][1], 0.05), m['P2'][0] / max(-m['P2'][1], 0.05))
for r in rows:
    r['score'] = sc(r['m']); r['rscore'] = rsc(r['m'])
    r['ok'] = r['m']['P1'][1] > -0.6 and r['m']['P2'][1] > -0.6 and r['expo'] > 0.3

# ---- 鄰近參數 ----
by = {SP.key(r['cfg']): r for r in rows}
vals = {}
for r in rows:
    for k, v in r['cfg'].items(): vals.setdefault((r['cfg']['fam'], k), set()).add(v if not isinstance(v, list) else tuple(v))
order = {kk: sorted(v, key=lambda x: (str(type(x)), x)) for kk, v in vals.items()}
def neighbors(c):
    out = []
    for k, v in c.items():
        if k == 'fam': continue
        o = order[(c['fam'], k)]
        if len(o) < 2: continue
        i = o.index(v)
        for d in (-1, 1):
            if 0 <= i + d < len(o):
                c2 = dict(c); c2[k] = o[i + d]; r2 = by.get(SP.key(c2))
                if r2: out.append(r2)
    return out
_seen = set(); _rows2 = []
for r in sorted(rows, key=lambda r: (len(SP.key(r['cfg'])), SP.key(r['cfg']))):
    sig_ = (r['cfg']['fam'], tuple(tuple(v) for v in r['m'].values()), r['expo'])
    if sig_ in _seen: r['dup'] = True; continue
    _seen.add(sig_)
cand = sorted([r for r in rows if r['ok'] and not r.get('dup')], key=lambda r: -r['score'])[:6000]
for r in cand:
    nb = neighbors(r['cfg']); r['nb_n'] = len(nb)
    r['nb_med'] = float(np.median([x['score'] for x in nb])) if nb else -9
    r['nb_r'] = float(np.median([x['rscore'] for x in nb])) if nb else -9
    r['robust'] = min(r['score'], r['nb_med'])
print('鄰近參數完成', flush=True)

# 取前 TOPN（報酬型）＋前 TOPN（風險調整型），每個家族＋排名方式最多 60 組，避免全是同一種
def diverse(lst, keyf, n, per=60):
    out, cnt, seen = [], {}, set()
    for r in sorted(lst, key=keyf):
        g = (r['cfg']['fam'], r['cfg'].get('kind', r['cfg'].get('rk', '')))
        if cnt.get(g, 0) >= per or SP.key(r['cfg']) in seen: continue
        cnt[g] = cnt.get(g, 0) + 1; out.append(r); seen.add(SP.key(r['cfg']))
        if len(out) >= n: break
    return out
A = diverse(cand, lambda r: -r['robust'], TOPN)
for r in cand: r['rrobust'] = min(r['rscore'], r['nb_r'])
B = diverse(cand, lambda r: -r['rrobust'], TOPN)
stage2, seen = [], set()
for r in A + B:
    k = SP.key(r['cfg'])
    if k not in seen: seen.add(k); stage2.append(r)
print('第二階段', len(stage2), '組', flush=True)

# ---- 第二階段重跑 ----
base = E.load(); SSK = {k: E.prep(dict(base), k) for k in (60, 100, 150)}
rng = np.random.default_rng(2026); N = len(base['codes']); MASKS = [rng.random(N) < 0.5 for _ in range(16)]
def per_metrics(S, W, cost=None):
    old = E.COST
    if cost: E.COST = cost
    r = E.run(S, W, 1.0, '2016-01-04', None); E.COST = old
    ds = S['dates'][S['dates'].index('2016-01-04'):][:len(r['eq'])]
    return SW.metrics(r['eq'], ds), r
def stage2_one(r):
    c = r['cfg']; S0 = SSK[c.get('topk', 100)]; out = {}
    SP.init(S0)
    W = SP.build(c)
    m2, _ = per_metrics(S0, W, cost=E.COST * 2); out['cost2'] = sc(m2)
    subs = []
    for mk in MASKS:
        S = dict(S0); S['E'] = S0['E'] & mk[None, :]; SP.init(S)
        m, _ = per_metrics(S, SP.build(c)); subs.append((sc(m), rsc(m)))
    subs = np.array(subs); out['sub_med'] = float(np.median(subs[:, 0])); out['sub_p20'] = float(np.percentile(subs[:, 0], 20))
    out['sub_r_med'] = float(np.median(subs[:, 1]))
    offs = []
    if c['fam'] == 'rot' and c['freq'] == 'm':
        for off in (5, 10, 15):
            SP.init(S0); m, _ = per_metrics(S0, SP.build(dict(c, off=off))); offs.append(sc(m))
    out['off_min'] = float(min(offs)) if offs else None
    SP.init(S0); W = SP.build(c)
    l1 = E.run_lots(S0, W, d0='2016-01-04', d1='2020-12-31'); l2 = E.run_lots(S0, W, d0='2021-01-01', d1='2024-12-31'); l3 = E.run_lots(S0, W, d0='2025-01-01')
    out['lots'] = {k: [round(x['cagr'], 4), round(x['mdd'], 4), round(x['fill'], 3)] for k, x in (('P1', l1), ('P2', l2), ('H', l3))}
    _, full = per_metrics(S0, W)
    eq = full['eq']; out['ret'] = (eq[1:] / eq[:-1] - 1).round(6).tolist()
    worst = [r['score'], r['nb_med'], out['cost2'], out['sub_p20']] + ([out['off_min']] if out['off_min'] is not None else [])
    out['final'] = float(min(worst))
    return SP.key(c), out
t0 = time.time()
with Pool(os.cpu_count() or 2) as P:
    res = dict(P.imap_unordered(stage2_one, stage2, chunksize=2))
print('第二階段完成', round(time.time() - t0), 's', flush=True)
for r in stage2: r.update(res[SP.key(r['cfg'])])

# ---- 名詞化與輸出 ----
FAMN = {'rot': '輪動', 'trend': '個股趨勢', 'brk': '突破', 'dip': '拉回買進', 'crash': '大跌後買進', 'rev': '營收爆發', 'event': '個股事件', 'mevent': '大盤事件', 'season': '季節性', 'cal': '日曆效應', 'indrev': '族群營收輪動', 'indmom': '族群動能', 'lowvol': '低波動'}
KN = {'mom': '漲幅', 'momskip': '漲幅(跳過近20天)', 'ramom': '漲幅÷波動', 'hi': '離N日新高', 'madist': '站上均線幅度'}
MK = {'none': '無大盤濾網', 'v1': '大盤v1濾網', 'm120': '大盤120日線', 'm20': '大盤月線', 'm200': '大盤200日線'}
def name(c):
    x = c['fam']; tail = f"｜股票池前{c.get('topk',100)}｜{'波動倒數加權' if c.get('wt')=='iv' else '等權'}{'｜同產業≤'+str(c['cap']) if c.get('cap') else ''}{'｜停損'+str(int(c['stop']*100))+'%' if c.get('stop') else ''}｜{MK[c.get('mkt','none')]}"
    if x == 'rot': return f"輪動：{KN[c['kind']]}{c['lb']}日 前{c['n']}名、{'每月' if c['freq']=='m' else '每週'}換股{'、個股>'+str(c['ma'])+'日線' if c['ma'] else ''}" + tail
    if x == 'trend': return f"個股趨勢：站上{c['ma']}日線持有、跌破×(1−{int(c['buf']*100)}%)出場、最多{c['n']}檔、依{KN[c['rk']]}{c['rlb']}日挑" + tail
    if x == 'brk': return f"突破：創{c['hi']}日新高＋量>{c['vm']}倍、跌破{c['ex']}日線出場{'、停損'+str(int(c['stop']*100))+'%' if c['stop'] else ''}、最多{c['n']}檔" + tail
    SN = {'vol': '量>{1}倍且收紅漲≥3%', 'volhi': '量>{1}倍且創{2}日新高', 'dry': '量縮到120日最低後突破20日高', 'cross': '站上{1}日線(之前10天在線下)',
          'gc': '{1}日線上穿{2}日線', 'box': '{1}日箱型(<20%)突破', 'squeeze': '布林收斂後突破上軌', 'gap': '跳空>{1}%且收紅', 'limitup': '漲停{1}天',
          'red': '連{1}天收漲', 'bottom': '離一年低點反彈{1}%', 'rs': '抗跌股(大盤站回月線那天)', 'hammer': '長下影(跌10天後)', 'limitdown': '跌停隔天買',
          'firsthi': '睽違半年再創一年新高', 'strong': '漲≥{1}%且收最高', 'lufirst': '睽違60天第一根漲停', 'lu3': '連3天漲停', 'tvjump': '成交值排名從100名外跳進前{1}', 'rshi': '相對大盤強度創新高(股價還沒)', 'rshi2': '相對強度與股價同創新高', 'lupull': '連2天漲停後拉回到5日線下', 'lowpos': '低位階(離高點>40%)+營收年增>30%站上月線', 'lu2in5': '5天內第2根漲停', 'luvol': '漲停且量>{1}倍', 'revacc': '營收年增連3月加速>20%', 'revlag': '營收年增>30%但股價落後', 'obv': 'OBV創新高但股價還沒'}
    if x == 'event':
        p = c['sig'].split('_'); t = SN[p[0]]
        for k_ in range(1, len(p)): t = t.replace('{' + str(k_) + '}', p[k_])
        EX = {'h': '持有{}天', 'ma': '跌破{}日線', 'tr': '從高點回落{}%'}
        ex = c['ex']; e = EX['ma' if ex.startswith('ma') else 'tr' if ex.startswith('tr') else 'h'].format(ex.lstrip('hmatr'))
        return f"事件：{t}→進場，依{ {'volr':'量比','mom120':'120日漲幅','lowvol':'低波動','liq':'成交值'}[c['rk']] }挑、最多{c['n']}檔、{e}出場{'、停損'+str(int(c['stop']*100))+'%' if c['stop'] else ''}{'、停利'+str(int(c['tp']*100))+'%' if c['tp'] else ''}{'、需站上'+str(c['fma'])+'日線' if c.get('fma') else ''}{'、需營收年增>'+str(int(c['frev']*100))+'%' if c.get('frev') is not None else ''}{'、需120日漲幅>0' if c.get('fmom') else ''}" + tail
    if x == 'mevent':
        TR = {'tx1': '大盤單日跌≥{}%', 'tx5': '大盤5日跌≥{}%', 'tx20': '大盤20日跌≥{}%', 'mr': '融資維持率<{}', 'mcut': '融資20日內減少≥{}%'}
        a, b = c['trig'].split('_'); PK = {'mom120': '之前最強', 'fall': '跌最多', 'liq': '成交值最大', 'lowvol': '最低波動'}
        return f"大盤事件：{TR[a].format(b)} → 買{PK[c['pick']]}的{c['n']}檔、{'持有'+c['ex'][1:]+'天' if c['ex'][0]=='h' else '大盤站回月線出場'}"
    if x == 'season':
        if c['kind'] == 'theme': return f"季節性：{c['theme']}（{','.join(c['theme_codes']) if c.get('theme_codes') else ''}）每年{c['m0']}月起持有{c['L']}個月"
        return f"季節性（走動式）：每月挑歷史同月最強的{c['k']}個族群×各{c['m']}檔（平均>{int(c['thr']*100)}%、至少{c['minyr']}年資料）"
    if x == 'cal':
        return f"日曆：春節前{c['n']}天買動能前10、節後{c['after']}天出" if c['kind'] == 'cny' else f"日曆：月底前{c['a']}天到月初第{c['b']}天持有成交值前20"
    if x == 'indmom':
        return f"族群動能：{c['lb']}日最強的{c['k']}個族群×各{c['m']}檔、每月換" + tail
    if x == 'indrev':
        return f"族群營收輪動：近三月營收年增最高的{c['k']}個族群×各{c['m']}檔（挑{'營收最強' if c['pick']=='rev' else '成交值最大'}）{'、股價>'+str(c['ma'])+'日線' if c['ma'] else ''}、每月第9個交易日換" + tail
    if x == 'lowvol':
        return f"低波動：{c['lb']}日波動最低{c['n']}檔{'（且在季線上）' if c['trend'] else ''}、每月換" + tail
    if x == 'crash':
        t = (c['tk'], c['tx']); PK = {'mom120': '之前最強', 'fall5': '跌最多', 'liq': '成交值最大', 'hi250': '離一年高點最近'}
        return f"大跌後買進：大盤{'單日' if t[0]=='d' else '5日'}跌≥{int(t[1]*100)}% → 買{PK[c['pick']]}的{c['n']}檔、{'持有'+c['ex'][1:]+'天' if c['ex'][0]=='h' else '大盤站回月線出場'}｜股票池前{c.get('topk',100)}"
    if x == 'rev':
        return f"營收爆發：{'單月' if c['met']=='yoy1' else '近三月'}營收年增>{int(c['thr']*100)}%{'、創12月新高' if c['nh'] else ''}{'、股價>'+str(c['ma'])+'日線' if c['ma'] else ''}、前{c['n']}名、每月第9個交易日換股" + tail
    k = f"乖離<−{int(c['k']*100)}%" if c['k'] < 1 else f"RSI2<{int(c['k'])}"
    return f"拉回買進：{'站上'+str(c['long'])+'日線、' if c['long'] else ''}{k}、出場 {c['ex']}、最多{c['n']}檔" + tail
EWR = None
def riskm(ret, bench_ret=None):
    r = np.array(ret); r = r[~np.isnan(r)]
    if len(r) < 60: return {}
    eq = np.cumprod(1 + r); pk = np.maximum.accumulate(eq); dd = eq / pk - 1
    yrs = len(r) / 245; cagr = eq[-1] ** (1 / yrs) - 1; mdd = dd.min()
    dn = r[r < 0]; dsd = np.sqrt((np.minimum(r, 0) ** 2).mean()) * np.sqrt(245)
    # 最長水下天數（回到前高要多久）
    under, longest = 0, 0
    for x in dd:
        under = under + 1 if x < 0 else 0; longest = max(longest, under)
    m = {}
    # 月報酬：每 21 天一段
    mr = [np.prod(1 + r[k:k + 21]) - 1 for k in range(0, len(r) - 20, 21)]
    out = dict(sortino=round(cagr / dsd, 2) if dsd > 0 else None, calmar=round(cagr / abs(mdd), 2) if mdd < 0 else None,
               vol=round(float(r.std() * np.sqrt(245)), 3), var95=round(float(np.percentile(r, 5)), 4),
               es95=round(float(r[r <= np.percentile(r, 5)].mean()), 4), ulcer=round(float(np.sqrt((dd ** 2).mean())), 3),
               hit_m=round(float(np.mean(np.array(mr) > 0)), 2), pf=round(float(r[r > 0].sum() / -dn.sum()), 2) if len(dn) else None,
               skew=round(float(((r - r.mean()) ** 3).mean() / r.std() ** 3), 2), recover_days=int(longest))
    if bench_ret is not None:
        b = np.array(bench_ret[:len(r)]); n = min(len(b), len(r)); b, rr = b[:n], r[:n]
        out['beta'] = round(float(np.cov(rr, b)[0, 1] / b.var()), 2)
        up, dw = b > 0, b < 0
        out['up_cap'] = round(float(rr[up].mean() / b[up].mean()), 2); out['down_cap'] = round(float(rr[dw].mean() / b[dw].mean()), 2)
    return out
import strat as St
_S100 = SSK[100]; _eb = E.run(_S100, St.ew(_S100), 1.0, '2016-01-04', None)['eq']; EWR = (_eb[1:] / _eb[:-1] - 1)
for r in stage2: r['risk'] = riskm(r['ret'], EWR)
fin = sorted(stage2, key=lambda r: -r['final'])
def pub(r):
    return dict(name=name(r['cfg']), cfg=r['cfg'], P1=r['m']['P1'], P2=r['m']['P2'], H=r['m'].get('H'), expo=r['expo'], turn=r['turn'],
                score=round(r['score'], 4), nb_med=round(r['nb_med'], 4), nb_n=r['nb_n'], cost2=round(r['cost2'], 4),
                sub_med=round(r['sub_med'], 4), sub_p20=round(r['sub_p20'], 4), off_min=r['off_min'], final=round(r['final'], 4), lots=r['lots'], risk=r.get('risk', {}))
top = [pub(r) for r in fin[:100]]
lots_ok = [pub(r) for r in fin if r['lots']['P1'][2] >= 0.7 and r['lots']['P2'][2] >= 0.6][:30]

# 兩兩組合（前 25 名、不同家族或不同排名方式）
blends = []
T25 = fin[:25]
for i in range(len(T25)):
    for j in range(i + 1, len(T25)):
        a, b = np.array(T25[i]['ret']), np.array(T25[j]['ret']); n = min(len(a), len(b)); r = (a[:n] + b[:n]) / 2
        eq = np.concatenate([[1], np.cumprod(1 + r)])
        ds = SSK[100]['dates'][SSK[100]['dates'].index('2016-01-04'):][:len(eq)]
        m = SW.metrics(eq, ds); corr = float(np.corrcoef(a[:n], b[:n])[0, 1])
        blends.append(dict(a=name(T25[i]['cfg']), b=name(T25[j]['cfg']), P1=m['P1'], P2=m['P2'], H=m.get('H'), corr=round(corr, 2), rscore=round(rsc(m), 3)))
blends.sort(key=lambda x: -x['rscore'])

fam_best = {}
for r in fin:
    fam_best.setdefault(r['cfg']['fam'], pub(r))
crash_rows = sorted([r for r in rows if r['expo'] <= 0.3 and r['m']['P1'][0] > 0 and r['m']['P2'][0] > 0], key=lambda r: -min(r['m']['P1'][0], r['m']['P2'][0]))[:20]
crash_top = [dict(name=name(r['cfg']), cfg=r['cfg'], P1=r['m']['P1'], P2=r['m']['P2'], H=r['m'].get('H'), expo=r['expo']) for r in crash_rows]
summary = dict(crash_top=crash_top, generated=time.strftime('%Y-%m-%d %H:%M'), n_total=len(rows), bench=bench, periods=SW.PER,
               top=top, lots_ok=lots_ok, fam_best=fam_best, blends=blends[:20])
json.dump(summary, open(os.path.join(OUT, 'summary.json'), 'w'), ensure_ascii=False, indent=1)
pc = lambda x: f"{x[0]*100:.1f}%／{x[1]*100:.0f}%" if x else '—'
L = [f"# 個股期策略大掃描結果（{summary['generated']}）", '',
     f"共 {len(rows)} 組參數。對照：等權持有 P1 {pc(bench['P1'])}、P2 {pc(bench['P2'])}、H {pc(bench['H'])}。",
     '挑選只用 P1（2016–2020）、P2（2021–2024）；H（2025 起）是事後驗證。最終分數＝各項檢查中最差的超額報酬（自己、鄰近參數、成本加倍、隨機股票池第 20 百分位、換股日偏移）。', '',
     '## 前 30 名（不限金額）', '', '| # | 策略 | P1 | P2 | H（驗證） | 最終分數 | 隨機股票池中位 | 20 萬整數口 P2（買到） |', '|---|---|---|---|---|---|---|---|']
for i, r in enumerate(top[:30], 1):
    L.append(f"| {i} | {r['name']} | {pc(r['P1'])} | {pc(r['P2'])} | {pc(r['H'])} | {r['final']*100:+.1f}% | {r['sub_med']*100:+.1f}% | {pc(r['lots']['P2'])}（{r['lots']['P2'][2]*100:.0f}%） |")
L += ['', '## 前 15 名的風險指標（全期 2016 起）', '', '索提諾＝報酬÷下跌波動；卡瑪＝年化÷最大回撤；最差 5% 日＝VaR95；尾端平均＝ES95；潰瘍指數＝回撤深度×時間；回本天數＝最長水下；β 與上漲／下跌捕獲率對照等權持有（下跌捕獲 <1 代表跌得比大盤少）。', '',
      '| # | 索提諾 | 卡瑪 | 年化波動 | 最差5%日 | 尾端平均 | 潰瘍 | 月勝率 | 獲利因子 | 偏態 | 最長回本(天) | β | 上漲捕獲 | 下跌捕獲 |', '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|']
for i, r in enumerate(top[:15], 1):
    k = r['risk']
    if not k: continue
    L.append(f"| {i} | {k['sortino']} | {k['calmar']} | {k['vol']*100:.0f}% | {k['var95']*100:.1f}% | {k['es95']*100:.1f}% | {k['ulcer']} | {k['hit_m']*100:.0f}% | {k['pf']} | {k['skew']} | {k['recover_days']} | {k.get('beta')} | {k.get('up_cap')} | {k.get('down_cap')} |")
L += ['', '## 20 萬買得到的（整數口、買到比例 P1≥70%、P2≥60%）', '', '| # | 策略 | 20 萬 P1 | 20 萬 P2 | 20 萬 H | 理想 P1 | 理想 P2 | 最終分數 |', '|---|---|---|---|---|---|---|---|']
for i, r in enumerate(lots_ok[:20], 1):
    L.append(f"| {i} | {r['name']} | {pc(r['lots']['P1'])} | {pc(r['lots']['P2'])} | {pc(r['lots']['H'])} | {pc(r['P1'])} | {pc(r['P2'])} | {r['final']*100:+.1f}% |")
L += ['', '## 各家族最佳', '']
for f, r in fam_best.items(): L.append(f"- {FAMN[f]}：{r['name']}｜P1 {pc(r['P1'])}、P2 {pc(r['P2'])}、H {pc(r['H'])}｜最終 {r['final']*100:+.1f}%")
if crash_top:
    L += ['', '## 低曝險策略（大部分時間空手：大跌後買進、大盤事件、季節性、日曆；用年化本身排，不和等權比）', '', '| 策略 | P1 | P2 | H | 平均曝險 |', '|---|---|---|---|---|']
    for r in crash_top[:10]: L.append(f"| {r['name']} | {pc(r['P1'])} | {pc(r['P2'])} | {pc(r['H'])} | {r['expo']*100:.0f}% |")
L += ['', '## 兩兩組合（各半資金）前 10，依風險調整分數', '']
for b in blends[:10]: L.append(f"- {b['a']} ＋ {b['b']}｜P1 {pc(b['P1'])}、P2 {pc(b['P2'])}、H {pc(b['H'])}｜相關 {b['corr']}")
open(os.path.join(OUT, 'summary.md'), 'w').write('\n'.join(L) + '\n')
print('完成', OUT)
