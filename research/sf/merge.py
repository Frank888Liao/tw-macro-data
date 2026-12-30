"""合併所有批次 → results/sf_overall.md
排序：final（各項檢查中最差的超額）；再用驗證期 H 篩：H ≥ 等權 H × 0.8 才列入「通過」
用法：python3 research/sf/merge.py"""
import json, glob, os, numpy as np
R = {}; LOW = []; ewh = None; n_total = 0
for f in sorted(glob.glob('results/sf_sweep_*/summary.json')):
    s = json.load(open(f)); g = f.split('sf_sweep_')[1].split('/')[0]; n_total += s['n_total']; ewh = s['bench']['H'][0]; bench = s['bench']
    for x in s['top'] + s.get('lots_ok', []):
        k = json.dumps(x['cfg'], sort_keys=True)
        if k not in R or x['final'] > R[k]['final']: R[k] = dict(x, grid=g)
    for x in s.get('crash_top', []): LOW.append(dict(x, grid=g))
rows = list(R.values())
# 結果完全相同的合併
seen, uniq = set(), []
for x in sorted(rows, key=lambda x: -x['final']):
    sig = (x['cfg']['fam'], tuple(x['P1']), tuple(x['P2']), tuple(x['H'] or []))
    if sig in seen: continue
    seen.add(sig); uniq.append(x)
ok = [x for x in uniq if x['H'] and x['H'][0] >= ewh * 0.8 and x['sub_med'] > 0]
bad = [x for x in uniq if x['H'] and x['H'][0] < ewh * 0.5]
pc = lambda v: f"{v[0]*100:.0f}%／{v[1]*100:.0f}%" if v else '—'
L = ['# 個股期策略整晚研究：總排名', '', f"合併 {len(glob.glob('results/sf_sweep_*/summary.json'))} 批、共約 {n_total:,} 組參數（各批前段班 {len(uniq)} 組進入比較）。",
     f"對照：等權持有 P1 {pc(bench['P1'])}、P2 {pc(bench['P2'])}、H {pc(bench['H'])}。", '',
     '「通過」＝挑選期（P1 2016–2020、P2 2021–2024）各項穩健檢查後的最終分數排名，再要求驗證期 H（2025 起，沒參與挑選）至少有等權持有的 8 成、隨機股票池中位數仍贏等權。', '',
     f"- 前段班 {len(uniq)} 組裡，通過 {len(ok)} 組；驗證期不到等權一半（疑似過度擬合）{len(bad)} 組。", '']
fam = {}
for x in uniq: fam.setdefault(x['cfg']['fam'], []).append(x)
L += ['## 各家族前段班在驗證期的表現', '', '| 家族 | 前段班組數 | 通過比例 | H 中位 |', '|---|---|---|---|']
FN = {'rot': '輪動', 'trend': '個股趨勢', 'brk': '突破', 'dip': '拉回買進', 'crash': '大跌後買進', 'rev': '營收爆發', 'event': '個股事件', 'mevent': '大盤事件', 'season': '季節性', 'cal': '日曆', 'indmom': '族群動能', 'lowvol': '低波動', 'indrev': '族群營收輪動'}
for k, v in sorted(fam.items(), key=lambda kv: -len(kv[1])):
    hs = [x['H'][0] for x in v if x['H']]; p = np.mean([x in ok for x in v])
    L.append(f"| {FN.get(k,k)} | {len(v)} | {p*100:.0f}% | {np.median(hs)*100:.0f}% |")
L += ['', '## 通過的前 20 名（不限金額，理想化：可小數口）', '', '| # | 策略 | P1 | P2 | H 驗證 | 最終分數 | 隨機股票池中位 | 成本加倍 |', '|---|---|---|---|---|---|---|---|']
for i, x in enumerate(ok[:20], 1):
    L.append(f"| {i} | {x['name']} | {pc(x['P1'])} | {pc(x['P2'])} | {pc(x['H'])} | {x['final']*100:+.1f}% | {x['sub_med']*100:+.1f}% | {x['cost2']*100:+.1f}% |")
lots = [x for x in ok if x['lots']['P1'][2] >= 0.7 and x['lots']['P2'][2] >= 0.7 and x['lots']['H'][2] >= 0.5]
L += ['', '## 20 萬買得到的前 10 名（整數口；三段買到比例 ≥70%／70%／50%）', '', '| # | 策略 | 20 萬 P1 | 20 萬 P2 | 20 萬 H | 買到比例 |', '|---|---|---|---|---|---|']
for i, x in enumerate(lots[:10], 1):
    l = x['lots']; L.append(f"| {i} | {x['name']} | {pc(l['P1'])} | {pc(l['P2'])} | {pc(l['H'])} | {l['P1'][2]*100:.0f}%／{l['P2'][2]*100:.0f}%／{l['H'][2]*100:.0f}% |")
L += ['', '## 各家族通過的最佳一組', '']
for k, v in fam.items():
    vv = [x for x in v if x in ok]
    if vv: x = vv[0]; L.append(f"- {FN.get(k,k)}：{x['name']}｜P1 {pc(x['P1'])}、P2 {pc(x['P2'])}、H {pc(x['H'])}")
    else: L.append(f"- {FN.get(k,k)}：沒有通過的（前段班驗證期都不到等權 8 成）")
LOW = sorted({json.dumps(x['cfg'], sort_keys=True): x for x in LOW}.values(), key=lambda x: -min(x['P1'][0], x['P2'][0]))
L += ['', '## 低曝險（大部分時間空手）前 10', '', '| 策略 | P1 | P2 | H | 曝險 |', '|---|---|---|---|---|']
for x in LOW[:10]: L.append(f"| {x['name']} | {pc(x['P1'])} | {pc(x['P2'])} | {pc(x['H'])} | {x['expo']*100:.0f}% |")
L += ['', '## 疑似過度擬合的例子（挑選期很好、驗證期不到等權一半）', '']
for x in bad[:8]: L.append(f"- {x['name']}｜P1 {pc(x['P1'])}、P2 {pc(x['P2'])} → H {pc(x['H'])}")
L += ['', '## 組合（第 6 輪，research/sf/combo.py）', '', '- 漲停 3 檔＋跳空 5 檔＋營收 5 檔 等分：P1 49%／−13%、P2 54%／−22%、H 94%／−20%；1.5 倍槓桿 78%／−20%、87%／−31%、159%／−29%。',
      '- 20 萬只能做 2 檔：「連 2 天漲停＋營收年增 >0、2 檔、回落 15%」整數口 P1 71%／−26%、P2 133%／−33%、H 160%／−48%。', '',
      '## 限制', '- 倖存者偏差（股票池＝今天的個股期標的）、未還原權息、開盤價成交（已排除隔天開盤鎖漲停的單）、沒有處置股保證金加成；多重比較：掃了約 32 萬組，前段班一定有運氣成分，所以要看驗證期與穩健檢查。']
open('results/sf_overall.md', 'w').write('\n'.join(L) + '\n')
json.dump(dict(ok=ok[:50], lots=lots[:20], low=LOW[:20], bench=bench, n_total=n_total), open('results/sf_overall.json', 'w'), ensure_ascii=False, indent=1)
print('ok', len(uniq), len(ok), len(lots))
