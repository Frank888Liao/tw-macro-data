"""全市場「近 4 季 EPS 比前 4 季成長」＋「月營收持續大增」篩選
近 4 季 EPS ≈ 收盤價 ÷ 本益比（證交所／櫃買中心的本益比用最近 4 季 EPS）。
比較 A 日（今天附近）與 B 日（一年前同一天附近）→ 近 4 季 vs 前 4 季。
月營收：公開資訊觀測站彙總表（全部上市＋上櫃），最近 3 個月各月的年增率、累計年增率。
用法：python scripts/screen_eps.py 2026-12-30 2025-12-30 [2026-11]
輸出：results/eps_growth.csv、results/eps_growth.md"""
import sys, os, re, json, html, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_tw as T
import fetch_extra as X

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
os.makedirs(OUT, exist_ok=True)

def near_day(d, back=8):
    """d 當天休市就往前找"""
    for k in range(back):
        x = d - dt.timedelta(days=k)
        if x.weekday() >= 5:
            continue
        q = T.twse_quotes(x)
        if q:
            return x, q
    raise SystemExit(f"{d} 附近找不到交易日")

def snapshot(d):
    d, q = near_day(d)
    px = {c: (v[0], v[1], v[4]) for c, v in q["L"].items()}        # 名稱、收盤、成交金額
    try:
        for c, v in T.tpex_quotes(d).items():
            px.setdefault(c, (v[0], v[1], v[4] if len(v) > 4 else None))
    except Exception as e:  # noqa
        print("! 上櫃行情", d, e)
    pe = T.pe_all(d)
    eps = {}
    for c, (name, cl, val) in px.items():
        p = pe.get(c)
        if cl and p and p[0] and p[0] > 0:
            eps[c] = cl / p[0]
    print(d, "行情", len(px), "本益比", len(pe), "可算 EPS", len(eps))
    return d, px, pe, eps

def mops_full(mk, y, m):
    """彙總表 → {代號: (名稱, 當月, 去年當月, 當月累計, 去年累計)}（仟元）"""
    out = {}
    for kind in (0, 1):
        u = f"https://mopsov.twse.com.tw/nas/t21/{mk}/t21sc03_{y - 1911}_{m}_{kind}.html"
        try:
            b = X.http(u, timeout=120)
        except Exception as e:  # noqa
            print("  !", mk, y, m, kind, e); continue
        t = b.decode("cp950", "replace")
        for r in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S | re.I):
            cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S | re.I)]
            if len(cells) >= 9 and re.match(r"^\d{4}[A-Z]?$", cells[0]):
                n = [X.num(v) for v in cells[2:10]]
                out[cells[0]] = (cells[1], n[0], n[2], n[5], n[6])
    return out

def yoy(a, b):
    return a / b - 1 if a is not None and b and b > 0 else None

def main(a, b, ym=None):
    A = dt.date.fromisoformat(a); B = dt.date.fromisoformat(b)
    dA, pxA, peA, epsA = snapshot(A)
    dB, pxB, peB, epsB = snapshot(B)
    # 最近 3 個月營收
    if ym:
        y, m = map(int, ym.split("-"))
    else:
        t = dA.replace(day=1) - dt.timedelta(days=1)
        y, m = (t.year, t.month) if dA.day > 10 else ((t.replace(day=1) - dt.timedelta(days=1)).year, (t.replace(day=1) - dt.timedelta(days=1)).month)
    months = []
    for k in range(3):
        mm = (y * 12 + m - 1 - k)
        months.append((mm // 12, mm % 12 + 1))
    rev = {}
    for (yy, mo) in months:
        cur = {}
        for mk in ("sii", "otc"):
            cur.update(mops_full(mk, yy, mo))
        rev[(yy, mo)] = cur
        print(f"營收 {yy}-{mo:02d}", len(cur), "家")
    ind = json.load(open(os.path.join(T.ROOT, "industry.json"), encoding="utf-8")) if os.path.exists(os.path.join(T.ROOT, "industry.json")) else {}
    lab = set()
    pl = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "research", "sf", "lab_universe.csv")
    if os.path.exists(pl):
        lab = {l.split(",")[0] for l in open(pl).read().split()[1:]}
    rows = []
    for c in sorted(set(epsA) | set(epsB)):
        if c.startswith("0"):           # ETF、受益憑證
            continue
        ea, eb = epsA.get(c), epsB.get(c)
        name, cl, val = pxA.get(c, (None, None, None))
        r = dict(code=c, name=name or (pxB.get(c, ("",))[0]), industry=ind.get(c, ""), close=cl, turnover=val,
                 pe_now=peA.get(c, [None])[0], eps4_now=ea, eps4_prev=eb, sf="有" if c in lab else "")
        r["eps_growth"] = (ea / eb - 1) if ea is not None and eb and eb > 0 else None
        r["turnaround"] = ea is not None and ea > 0 and (eb is None or eb <= 0) and c in peB    # 去年本益比為空＝虧損
        ys = []
        for (yy, mo) in months:
            v = rev[(yy, mo)].get(c)
            ys.append(yoy(v[1], v[2]) if v else None)
        r["rev_yoy_m"] = ys
        last = rev[months[0]].get(c)
        r["rev_yoy_cum"] = yoy(last[3], last[4]) if last else None
        rows.append(r)
    # 篩選
    def strong(r, th=0.2):
        return all(v is not None and v >= th for v in r["rev_yoy_m"]) and (r["rev_yoy_cum"] or 0) >= th
    pick = [r for r in rows if r["eps_growth"] is not None and r["eps_growth"] >= 0.5 and strong(r)]
    pick.sort(key=lambda r: -r["eps_growth"])
    turn = [r for r in rows if r["eps_growth"] is None and (r["eps4_now"] or 0) > 0 and (r["eps4_prev"] is None) and strong(r)]
    # 輸出 CSV（全部有 EPS 成長資料的）
    import csv
    with open(os.path.join(OUT, "eps_growth.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["代號", "名稱", "產業", "收盤", "成交金額", "本益比", "近4季EPS", "前4季EPS", "EPS成長", "營收年增(最近月)", "營收年增(前1月)", "營收年增(前2月)", "累計營收年增", "個股期", "符合條件"])
        for r in sorted(rows, key=lambda r: -(r["eps_growth"] if r["eps_growth"] is not None else -9)):
            f2 = lambda v: "" if v is None else round(v, 4)
            w.writerow([r["code"], r["name"], r["industry"], r["close"], r["turnover"], r["pe_now"], f2(r["eps4_now"]), f2(r["eps4_prev"]), f2(r["eps_growth"])] +
                       [f2(v) for v in r["rev_yoy_m"]] + [f2(r["rev_yoy_cum"]), r["sf"], "是" if r in pick else ""])
    pc = lambda v: "—" if v is None else f"{v*100:+.0f}%"
    L = [f"# 近 4 季 EPS 成長 ≥50% 且營收持續大增（{dA} vs {dB}）", "",
         f"- 近 4 季 EPS＝收盤 ÷ 本益比（{dA}）；前 4 季 EPS＝一年前（{dB}）同算法。本益比空白＝虧損或無資料。",
         f"- 營收持續大增：{months[2][0]}-{months[2][1]:02d}～{months[0][0]}-{months[0][1]:02d} 每個月年增 ≥20%，且今年累計年增 ≥20%。",
         f"- 全市場可比較 {sum(1 for r in rows if r['eps_growth'] is not None)} 家；符合 **{len(pick)}** 家；另有轉虧為盈且營收大增 {len(turn)} 家。", "",
         "| # | 代號 | 名稱 | 產業 | 收盤 | 本益比 | 近4季EPS | 前4季EPS | EPS成長 | 營收年增(近3月) | 累計 | 個股期 |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(pick, 1):
        L.append(f"| {i} | {r['code']} | {r['name']} | {r['industry']} | {r['close']} | {r['pe_now']} | {r['eps4_now']:.2f} | {r['eps4_prev']:.2f} | {pc(r['eps_growth'])} | {' / '.join(pc(v) for v in r['rev_yoy_m'])} | {pc(r['rev_yoy_cum'])} | {r['sf']} |")
    L += ["", "## 轉虧為盈＋營收持續大增", ""] + [f"- {r['code']} {r['name']}（{r['industry']}）近4季EPS {r['eps4_now']:.2f}、營收年增 {' / '.join(pc(v) for v in r['rev_yoy_m'])}" for r in turn]
    open(os.path.join(OUT, "eps_growth.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    json.dump(dict(dA=str(dA), dB=str(dB), months=months, pick=[r["code"] for r in pick], turn=[r["code"] for r in turn]), open(os.path.join(OUT, "eps_growth_meta.json"), "w"))
    print("符合", len(pick), "家；轉虧為盈", len(turn), "家")

if __name__ == "__main__":
    main(*sys.argv[1:])
