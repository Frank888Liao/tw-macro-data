#!/usr/bin/env python3
"""強勢輪動（策略 E）紙上追蹤。用法：python3 rotation.py out → out/rot.json
規則：股票池＝universe150.csv（2026-11-22：個股期標的扣掉金融保險業 16 檔後，60 日平均成交值最大的 150 檔）。
  其中約 70 檔只有 2025-09 起的收盤資料、沒有開盤價（pxdata.py 來源 B）：換股日用當天收盤價代替開盤價。
  每月第一個交易日收盤，只排「前 60 個交易日平均成交值 ≥ 5 億元」的標的，依 120 日漲幅排名。
  紙上追蹤（2026-11-21 改）：用「可執行版 B10」——假想 20 萬、整數口個股期（有小型合約用小型 100 股，否則一般 2000 股）：
    在前 10 名內由上往下，挑「一口名目 ≤ 帳戶權益 ÷ 3」的標的，湊滿 3 檔；不夠就放現金。每檔口數＝權益÷3÷一口名目（取整數）。不加槓桿。
  回測參考曲線（curve、PAPER_START 之前的月份）：理想版（可買零股、前 3 名等權）。
隔一個交易日開盤換股，持有到下個月同一時點。不加大盤濾網。
資料：dmsoul76823-bit/tw-stock-data（日 K，未還原權息；單日漲跌超過 10.5% 視為除權息等公司行動，當日報酬記 0）；合約大小 sf_spec.json。"""
import sys, os, csv, io, json, urllib.request, datetime as dt

UNIVERSE = ["2330", "2454", "2408", "2327", "2344", "2308", "3037", "2303", "2317", "3481", "6770", "1303", "8299",
            "2337", "4958", "2313", "3189", "8046", "3017", "3711", "2383", "3105", "3443", "6669", "6274", "2368",
            "3661", "3231", "2449", "2345"]
NAMES = {"2330": "台積電", "2454": "聯發科", "2408": "南亞科", "2327": "國巨", "2344": "華邦電", "2308": "台達電",
         "3037": "欣興", "2303": "聯電", "2317": "鴻海", "3481": "群創", "6770": "力積電", "1303": "南亞", "8299": "群聯",
         "2337": "旺宏", "4958": "臻鼎-KY", "2313": "華通", "3189": "景碩", "8046": "南電", "3017": "奇鋐", "3711": "日月光投控",
         "2383": "台光電", "3105": "穩懋", "3443": "創意", "6669": "緯穎", "6274": "台燿", "2368": "金像電", "3661": "世芯-KY",
         "3231": "緯創", "2449": "京元電子", "2345": "智邦"}
URL = "https://raw.githubusercontent.com/dmsoul76823-bit/tw-stock-data/main/data/"
HERE = os.path.dirname(os.path.abspath(__file__))
import pxdata
try:      # 150 檔股票池（失敗就退回原本 30 檔）
    _rows = list(csv.DictReader(open(os.path.join(HERE, "universe150.csv"), encoding="utf-8")))
    UNIVERSE = [r["code"] for r in _rows]
    NAMES = dict(NAMES, **{r["code"]: r["name"] for r in _rows})
except Exception as _e:  # noqa
    print("! universe150.csv 讀不到，用原本 30 檔：", _e)
N, LB, COST, CAP, TOPK = 3, 120, 0.003, 200000, 10
LIQ = 5e8               # 選股日前 60 個交易日平均成交值門檻（元）
FCOST = 0.0015          # 紙上（期貨）單邊成本
PAPER_START = "2027-01"     # 2027-01-01 使用者決定：紙上追蹤從 2027 年 1 月換股起算（原 2026-12）
BT_STATS = {"P1": "可執行版 B10（20 萬起、整數口、成交值 ≥5 億）回測，只能用有長期資料的 90 檔非金融股：2015-07～2020 年化 +43%、最大回撤 −37%（等權持有 +18%／−31%）",
            "P2": "2021～2026：+52%／−48%（等權持有 +22%／−33%）；近 3 年 +43%／−40%（等權 +27%／−33%）。新加入的約 70 檔只有 1 年多的資料，沒有回測過",
            "warn": "回測用的是「今天」的熱門股（倖存者偏差），動能策略受影響最大，實際一定比回測差；2025、2026 連兩年輸給等權持有。B10 的小型合約名單用今天的（早年其實沒有）。"}


def get(name):
    with urllib.request.urlopen(URL + name, timeout=30) as r:
        return list(csv.DictReader(io.StringIO(r.read().decode("utf-8"))))


def fnum(x):
    try:
        v = float(x)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


TVAL = {}


def load(code):
    rows = get(f"prices/{code}.csv")
    o, c = {}, {}
    tv = TVAL.setdefault(code, {})
    last = None
    for r in rows:
        cl = fnum(r["close"]) or last
        if not cl:
            continue
        c[r["date"]] = cl
        o[r["date"]] = fnum(r["open"]) or cl
        tv[r["date"]] = (fnum(r.get("volume")) or 0) * cl
        last = cl
    return o, c


def mults():
    try:
        s = json.load(open(os.path.join(HERE, "sf_spec.json"), encoding="utf-8"))
        return {c: (s["mini_lot"] if s["codes"].get(c, {}).get("mini") else s["lot"]) for c in UNIVERSE}
    except Exception as e:  # noqa
        print("! sf_spec.json 讀不到，全部當一般合約 2000 股：", e)
        return {c: 2000 for c in UNIVERSE}


def b10(sc, price, eq, mult, n=N, stretch=0):
    """sc＝排名 [(r120, code)…]；回傳 {code: 口數}。
    n＝持有幾檔（每檔配置 權益÷n）；stretch＞0：配置買不到 1 口、但一口名目 ≤ stretch×權益÷n 時買 1 口（只在買不起時放寬）。"""
    al, out = eq / n, {}
    for _, c in sc[:TOPK]:
        nt = price(c) * mult[c]
        q = int(al // nt) if nt else 0
        if q < 1 and stretch and nt and nt <= stretch * al:
            q = 1
        if q >= 1:
            out[c] = q
        if len(out) == n:
            break
    return out


# 和 B10 並排紙上追蹤的改良版（2026-12-05 使用者決定；研究見 planning/14、e_lev.py）
VARIANTS = [("s15", "B10＋買不起時放寬到 1.5 倍", {"stretch": 1.5}), ("n2", "B10 持 2 檔", {"n": 2})]
VAR_START = "2027-01"


def main(out):
    names = NAMES
    MULT = mults()
    O, C = {}, {}
    DATA, SRC_B = pxdata.load_all(UNIVERSE)
    for code in UNIVERSE:
        rows = DATA.get(code) or []
        if len(rows) < 2:
            print("skip", code, "沒有資料"); continue
        O[code] = {d: (op or cl) for d, op, cl, tv in rows}       # 沒有開盤價的用收盤價
        C[code] = {d: cl for d, op, cl, tv in rows}
        TVAL[code] = {d: tv for d, op, cl, tv in rows}
    tx = get("prices/TAIEX.csv")
    last_px = max(max(C[c]) for c in C)
    have = {d for c in C for d in C[c]}
    days = sorted({r["date"] for r in tx if r["date"] >= "2024-01-01"} | {d for d in have if d >= "2024-01-01"})   # TAIEX 檔若晚更新，用個股日期補
    days = [d for d in days if d <= last_px]
    days = [d for d in days if sum(d in C[c] for c in C) >= len(C) * 0.8]      # 只用大部分股票都有資料的日子
    idx = {c: sorted(C[c]) for c in C}
    pos = {c: {d: k for k, d in enumerate(idx[c])} for c in C}

    def r120(c, d):
        k = pos[c].get(d)
        if k is None or k < LB:
            return None
        return C[c][d] / C[c][idx[c][k - LB]] - 1

    def liquid(c, d):
        k = pos[c].get(d)
        if k is None:
            return False
        w = [TVAL[c].get(x, 0) for x in idx[c][max(0, k - 59):k + 1]]
        return sum(w) / len(w) >= LIQ

    def rank(d):
        return sorted(((r120(c, d), c) for c in C if r120(c, d) is not None and liquid(c, d)), reverse=True)

    def ok(a, b):
        return a and b and abs(b / a - 1) <= 0.105

    def dret(c, a, b, oa=False):
        """c 從 a（收盤或開盤）到 b 收盤的報酬；公司行動跳空記 0。"""
        pa = O[c][a] if oa else C[c].get(a)
        pb = C[c].get(b)
        if not pa or not pb:
            return 0.0
        r = pb / pa - 1
        return 0.0 if abs(r) > 0.105 else r

    # 月初（每月第一個交易日）→ 排名；隔一個交易日開盤執行
    firsts = [k for k in range(1, len(days)) if days[k][:7] != days[k - 1][:7]]
    months = []
    for k in firsts:
        sc = rank(days[k])
        months.append({"month": days[k][:7], "rank_day": days[k], "exec_day": days[k + 1] if k + 1 < len(days) else None,
                       "sc": sc, "picks": [c for _, c in sc[:N]], "r120": {c: round(v, 4) for v, c in sc[:N]}})
    # ---- 理想版（回測參考曲線）----
    eq, bh, hold, curve, prev = 1.0, 1.0, [], [], None
    mrows = []
    ex_map = {m["exec_day"]: m for m in months if m["exec_day"]}
    cur_m, m_start_eq, m_start_bh = None, 1.0, 1.0
    I_base = None
    # ---- 紙上 B10（整數口）----
    P_E, P_pos, P_curve, P_m0, P_cur = None, {}, [], None, None
    for d in days:
        if prev:
            if d in ex_map:        # 今天開盤換股：昨收→今開 用舊持股，今開→今收 用新持股
                m = ex_map[d]
                def gap(c):
                    a, b = C[c].get(prev), O[c].get(d)
                    r = b / a - 1 if a and b else 0.0
                    return 0.0 if abs(r) > 0.105 else r
                r_old = sum(gap(c) for c in hold) / len(hold) if hold else 0.0
                turn = len(set(m["picks"]) ^ set(hold)) / (2 * N)
                r_new = sum(dret(c, d, d, oa=True) for c in m["picks"]) / N
                g = (1 + r_old) * (1 - turn * COST) * (1 + r_new)
                if cur_m and cur_m["month"] < PAPER_START:
                    mrows.append({"month": cur_m["month"], "picks": cur_m["picks"], "r120": cur_m["r120"], "ret": round(eq * (1 + r_old) / m_start_eq - 1, 4),
                                  "bh": round(bh / m_start_bh - 1, 4)})
                m_start_eq, m_start_bh = eq * (1 + r_old) * (1 - turn * COST), bh
                if I_base is None and m["month"] >= PAPER_START:      # 不限金額（理想版）從紙上起始月的換股開盤算起
                    I_base = (m_start_eq, bh)
                eq *= g; hold = m["picks"]; cur_m = m
                # 紙上 B10
                if m["month"] >= PAPER_START:
                    if P_E is None:
                        P_E = float(CAP)
                    else:
                        for c, q in P_pos.items():          # 昨收 → 今開（舊持股）
                            if ok(C[c].get(prev), O[c].get(d)):
                                P_E += q * MULT[c] * (O[c][d] - C[c][prev])
                        if P_cur:
                            mrows.append({"month": P_cur["month"], "picks": list(P_pos), "lots": P_pos, "r120": P_cur["r120"],
                                          "ret": round(P_E / P_m0 - 1, 4), "bh": round(bh / P_cur["bh0"] - 1, 4), "b10": True})
                    new = b10(m["sc"], lambda c: C[c].get(m["rank_day"]), P_E, MULT)
                    tv = sum(abs(new.get(c, 0) - P_pos.get(c, 0)) * MULT[c] * O[c][d] for c in set(new) | set(P_pos))
                    P_E -= tv * FCOST
                    P_pos, P_m0 = new, P_E
                    P_cur = {"month": m["month"], "bh0": bh, "r120": {c: round(r120(c, m["rank_day"]), 4) for c in new}}
                    for c, q in P_pos.items():              # 今開 → 今收
                        if ok(O[c].get(d), C[c].get(d)):
                            P_E += q * MULT[c] * (C[c][d] - O[c][d])
            else:
                if hold:
                    eq *= 1 + sum(dret(c, prev, d) for c in hold) / len(hold)
                if P_E is not None:
                    for c, q in P_pos.items():
                        if ok(C[c].get(prev), C[c].get(d)):
                            P_E += q * MULT[c] * (C[c][d] - C[c][prev])
            bh *= 1 + sum(dret(c, prev, d) for c in C) / len(C)
        curve.append([d, round(eq, 4), round(bh, 4)])
        if P_E is not None:
            P_curve.append([d, round(P_E)])
        prev = d
    if P_cur:
        current = {"month": P_cur["month"], "picks": list(P_pos), "lots": P_pos, "r120": P_cur["r120"], "ret": round(P_E / P_m0 - 1, 4),
                   "bh": round(bh / P_cur["bh0"] - 1, 4), "open": True, "b10": True}
    elif cur_m:
        current = {"month": cur_m["month"], "picks": cur_m["picks"], "r120": cur_m["r120"], "ret": round(eq / m_start_eq - 1, 4),
                   "bh": round(bh / m_start_bh - 1, 4), "open": True}
    else:
        current = None
    if current:
        mrows.append(current)
    last = days[-1]

    # ---- 改良版紙上追蹤（規則同 B10，只換 b10 的參數；VAR_START 的換股日起算）----
    def track(kw):
        E, pos, rows, cur, m0, crv = None, {}, [], None, None, []
        for j, d in enumerate(days):
            p = days[j - 1] if j else None
            if p and d in ex_map and ex_map[d]["month"] >= VAR_START:
                m = ex_map[d]
                if E is None:
                    E = float(CAP)
                else:
                    for c, q in pos.items():
                        if ok(C[c].get(p), O[c].get(d)):
                            E += q * MULT[c] * (O[c][d] - C[c][p])
                    if cur:
                        rows.append({"month": cur, "lots": pos, "ret": round(E / m0 - 1, 4)})
                new = b10(m["sc"], lambda c: C[c].get(m["rank_day"]), E, MULT, **kw)
                E -= sum(abs(new.get(c, 0) - pos.get(c, 0)) * MULT[c] * O[c][d] for c in set(new) | set(pos)) * FCOST
                pos, m0, cur = new, E, m["month"]
                for c, q in pos.items():
                    if ok(O[c].get(d), C[c].get(d)):
                        E += q * MULT[c] * (C[c][d] - O[c][d])
            elif p and E is not None:
                for c, q in pos.items():
                    if ok(C[c].get(p), C[c].get(d)):
                        E += q * MULT[c] * (C[c][d] - C[c][p])
            if E is not None:
                crv.append([d, round(E)])
        eq = E if E is not None else CAP
        if cur:
            rows.append({"month": cur, "lots": pos, "ret": round(E / m0 - 1, 4), "open": True})
        nl = b10(months[-1]["sc"], lambda c: C[c][last], eq, MULT, **kw) if rank_today and months[-1]["month"] >= VAR_START else None
        pv = b10(rank(last), lambda c: C[c][last], eq, MULT, **kw)
        return {"started": E is not None, "eq": round(eq), "lots": pos, "months": rows[-12:], "curve": crv[-260:],
                "new_lots": nl, "preview": [{"code": c, "name": names.get(c, ""), "lots": q, "notional": round(C[c][last] * MULT[c])} for c, q in pv.items()]}
    live = [{"code": c, "name": names.get(c, ""), "r120": round(v, 4), "close": C[c][last]} for v, c in rank(last)[:10]]
    E_now = P_E if P_E is not None else CAP
    prev_lots = b10(rank(last), lambda c: C[c][last], E_now, MULT)
    preview = [{"code": c, "name": names.get(c, ""), "lots": q, "mult": MULT[c], "notional": round(C[c][last] * MULT[c])} for c, q in prev_lots.items()]
    y, mo = int(last[:4]), int(last[5:7])
    nxt = dt.date(y + (mo == 12), mo % 12 + 1, 1)
    while nxt.weekday() >= 5:
        nxt += dt.timedelta(days=1)
    rank_today = bool(months) and months[-1]["rank_day"] == last
    new_picks = new_lots = None
    if rank_today:
        if months[-1]["month"] >= PAPER_START:
            new_lots = b10(months[-1]["sc"], lambda c: C[c][last], E_now, MULT)
            new_picks = list(new_lots)
        else:
            new_picks = months[-1]["picks"]
    # ---- 不限金額（只看條件）：理想版＝前 3 名等權、可買零股，不管一口多少錢 ----
    try:
        IMP = {c: v["im"] for c, v in json.load(open(os.path.join(HERE, "sf_spec.json"), encoding="utf-8"))["codes"].items()}
    except Exception:  # noqa
        IMP = {}

    try:      # 產業別（使用者 GitHub 每天從證交所／櫃買抓）
        with urllib.request.urlopen("https://raw.githubusercontent.com/Frank888Liao/tw-macro-data/main/data/tw/industry.json", timeout=30) as r:
            IND = json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa
        print("! 產業別讀不到：", e); IND = {}

    def tv60(c, d):
        k = pos[c].get(d)
        if k is None:
            return None
        w = [TVAL[c].get(x, 0) for x in idx[c][max(0, k - 59):k + 1]]
        return sum(w) / len(w)

    def detail(c, rk, d_rank, entry=None):
        """個股明細：排名條件（第幾名、120 日漲幅、60 日均成交值）、合約大小、一口名目與保證金、每 100 萬（分 3 檔）可買幾口；有進場日就加進場價與報酬。"""
        px = C[c][last]
        nt = px * MULT[c]
        o = {"code": c, "name": names.get(c, ""), "ind": IND.get(c, ""), "rank": rk, "r120": round(r120(c, d_rank) or 0, 4), "rank_day": d_rank,
             "tv60": round((tv60(c, d_rank) or 0) / 1e8, 1), "mini": MULT[c] == 100, "mult": MULT[c], "close": px,
             "notional": round(nt), "im_pct": IMP.get(c), "margin": round(nt * IMP[c] / 100) if IMP.get(c) else None,
             "per100": round(1e6 / N / nt, 2) if nt else None}
        if entry:
            ep = O[c].get(entry) or C[c].get(entry)
            o.update(entry_day=entry, entry_px=ep, ret=round(px / ep - 1, 4) if ep else None)
        return o
    ideal = None
    if cur_m:
      try:      # 明細失敗不影響 B10 與 rot.json
        ideal = {"month": cur_m["month"], "picks": [{"code": c, "name": names.get(c, ""), "r120": cur_m["r120"].get(c)} for c in cur_m["picks"]],
                 "detail": [detail(c, k + 1, cur_m["rank_day"], cur_m["exec_day"]) for k, c in enumerate(cur_m["picks"])],
                 "preview_detail": [detail(c, k + 1, last) for k, (v, c) in enumerate(rank(last)[:N])],
                 "all": [detail(c, k + 1, last) for k, (v, c) in enumerate(rank(last))],     # 今天收盤所有符合條件（成交值 ≥ 門檻、有 120 日資料）的，依 120 日漲幅排
                 "pool": len(C), "liq_min": LIQ / 1e8, "lb": LB,
                 "ret_month": round(eq / m_start_eq - 1, 4), "since": PAPER_START,
                 "ret_since": round(eq / I_base[0] - 1, 4) if I_base else None, "bh_since": round(bh / I_base[1] - 1, 4) if I_base else None,
                 "new_picks": [{"code": c, "name": names.get(c, "")} for c in months[-1]["picks"]] if rank_today else None,
                 "preview": [{"code": x["code"], "name": x["name"], "r120": x["r120"]} for x in live[:N]]}
      except Exception as e:  # noqa
        print("! 不限金額明細失敗：", e)
    variants = []
    for key, vname, kw in VARIANTS:
        try:
            variants.append({"key": key, "name": vname, "params": kw, "start": VAR_START, **track(kw)})
        except Exception as e:  # noqa  改良版失敗不影響 B10
            print("! 改良版", key, "失敗：", e)
    for m in mrows:
        m.pop("sc", None)
    res = {"last_date": last,
           "rule": f"股票池 {len(C)} 檔個股期標的，只排前 60 日平均成交值 ≥ {LIQ / 1e8:.0f} 億的；每月第一個交易日收盤排 120 日漲幅；<b>可執行版 B10</b>：在前 {TOPK} 名內由上往下，挑一口名目 ≤ 權益 ÷ {N} 的個股期，湊滿 {N} 檔（不夠就放現金），整數口、不加槓桿；隔一個交易日開盤換股，持有一個月。",
           "paper_start": PAPER_START, "names": {c: names.get(c, "") for c in C}, "mode": "B10",
           "current": current, "months": mrows[-12:], "live": live, "b10_preview": preview, "b10_equity": round(E_now),
           "next_rank_day": nxt.isoformat(), "paper": {"cap": CAP, "curve": P_curve[-260:], "eq": round(P_E) if P_E is not None else None},
           "curve": curve[-260:], "bt": BT_STATS,
           "rank_today": rank_today, "new_picks": new_picks, "new_lots": new_lots, "variants": variants, "var_start": VAR_START, "ideal": ideal}
    os.makedirs(out, exist_ok=True)
    json.dump(res, open(os.path.join(out, "rot.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("rot", last, "本月", current and current["picks"], "| 理想前 3", [x["code"] for x in live[:3]],
          "| B10 預覽", {x["code"]: x["lots"] for x in preview}, "| 紙上", res["paper"]["eq"],
          "| 改良版", {v["key"]: (v["eq"], {x["code"]: x["lots"] for x in v["preview"]}) for v in variants})


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "out")
