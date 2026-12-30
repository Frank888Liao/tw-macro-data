"""大量參數掃描（GitHub Actions 平行跑）
用法：python3 sweep.py <shard> <總 shard 數> <輸出資料夾>
每組參數跑一次 2016-01-04 起的全期，再切成 P1 2016–2020、P2 2021–2024、H（保留驗證）2025 起 算年化與回撤。
選策略只看 P1、P2；H 是事後驗證用，避免挑到「剛好近兩年運氣好」的。"""
import sys, os, json, time, numpy as np
from multiprocessing import Pool
import sfeng as E, space as SP, ideas as ID

PER = {'P1': ('2016-01-04', '2020-12-31'), 'P2': ('2021-01-01', '2024-12-31'), 'H': ('2025-01-01', '2099-12-31')}
S = None; SS = {}

def metrics(eq, dates):
    out = {}
    for k, (a, b) in PER.items():
        idx = [i for i, d in enumerate(dates) if a <= d <= b]
        if len(idx) < 30: continue
        e = eq[idx[0]:idx[-1] + 1]; yrs = (len(e) - 1) / 245
        cagr = (e[-1] / e[0]) ** (1 / yrs) - 1 if e[-1] > 0 and e[0] > 0 else -1
        mdd = float((e / np.maximum.accumulate(e) - 1).min())
        out[k] = [round(float(cagr), 4), round(mdd, 4)]
    return out

def use(topk):
    global S
    if SS.get('cur') != topk:
        S = SS[topk]; SP.init(S); SS['cur'] = topk

def one(c):
    t = time.time()
    try:
        use(c.get('topk', 100))
        W = SP.build(c)
        r = E.run(S, W, 1.0, '2016-01-04', None)
        ds = S['dates'][S['dates'].index('2016-01-04'):][:len(r['eq'])]
        m = metrics(r['eq'], ds)
        return dict(cfg=c, m=m, expo=round(r['expo'], 3), turn=round(r['turn'], 1), sec=round(time.time() - t, 2))
    except Exception as e:
        return dict(cfg=c, err=repr(e))

def init():
    SS['cur'] = None

if __name__ == '__main__':
    shard, of, outdir = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    lim = int(sys.argv[4]) if len(sys.argv) > 4 else None
    os.makedirs(outdir, exist_ok=True)
    base = E.load()
    for k in (60, 100, 150): SS[k] = E.prep(dict(base), k)
    S = SS[100]; SP.init(S)
    G = {'extra': SP.grid_extra, 'ideas': ID.grid_ideas, 'r4': ID.grid_r4, 'r5': ID.grid_r5, 'r7': ID.grid_r7}.get(os.environ.get('SF_GRID'), SP.grid_big)(); mine = [c for i, c in enumerate(G) if i % of == shard][:lim]
    # 同一個 topk 放在一起跑，少換快取
    mine.sort(key=lambda c: c.get('topk', 100))
    # 對照組
    if shard == 0:
        import strat as St
        r = E.run(S, St.ew(S), 1.0, '2016-01-04', None)
        ds = S['dates'][S['dates'].index('2016-01-04'):][:len(r['eq'])]
        json.dump({'ew': metrics(r['eq'], ds)}, open(os.path.join(outdir, 'bench.json'), 'w'))
    t0 = time.time(); n = 0
    with Pool(os.cpu_count() or 2, initializer=init) as P, open(os.path.join(outdir, f'shard_{shard:02d}.jsonl'), 'w') as f:
        for res in P.imap_unordered(one, mine, chunksize=4):
            f.write(json.dumps(res, ensure_ascii=False) + '\n'); n += 1
            if n % 50 == 0: print(f'{n}/{len(mine)} {time.time()-t0:.0f}s', flush=True)
    print('done', n, 'in', round(time.time() - t0), 's；全部', len(G), '組')
