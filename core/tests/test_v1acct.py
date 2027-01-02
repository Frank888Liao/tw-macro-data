"""core/v1acct.py 必須和正式的每日紙上交易（dashboard/v1_daily.py 的 paper）算出一模一樣的結果。
執行：python3 -m pytest -q core/tests/"""
import os, sys, random
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "dashboard")); sys.path.insert(0, os.path.join(ROOT, "core"))
import v1_daily as VD, strategy as S, v1acct as A


def synth(seed, n=400, vol=0.025, crash_at=None):
    rnd = random.Random(seed)
    d, basis, px, ct = [], {}, 20000.0, 202401
    for i in range(n):
        o = px * (1 + rnd.gauss(0, vol / 3))
        c = o * (1 + rnd.gauss(0.0006, vol))
        if crash_at and i == crash_at: c = o * 0.80           # 單日 −20%：測斷頭
        h, l = max(o, c) * (1 + abs(rnd.gauss(0, vol / 3))), min(o, c) * (1 - abs(rnd.gauss(0, vol / 3)))
        date = f"{2020 + i // 240:04d}-{(i // 20) % 12 + 1:02d}-{i % 20 + 1:02d}"
        if i % 21 == 0: ct += 1                                # 每 21 天轉倉
        basis[date] = {"idx": c, "fut": c + rnd.uniform(-60, 60), "ct": str(ct)}
        d.append((date, o, h, l, c)); px = c
    return d, basis


def both(d, basis, lev, why):
    VD.PAPER_START = d[1][0]
    a = VD.paper(d, lev, why, basis)
    start = next(i for i, r in enumerate(d) if r[0] >= VD.PAPER_START)
    b = A.run(A.est_index_bars(d, lev, why, basis, start), cap=VD.CAP, kind="EST_INDEX", why_text=S.WHY_TEXT)
    return a, b


def same(a, b):
    """核心在資產歸零那天停止；每日版會繼續記錄負數。比到核心停止那天為止必須完全相同。"""
    n = len(b["equity"])
    assert a["equity"][:n] == b["equity"], "每日權益不同"
    last = b["equity"][-1][0]
    bt = [t for t in b["trades"] if t["act"] != "預備金補回"]      # 核心多記的資金移轉事件（每日版沒記）
    assert [t for t in a["trades"] if t["date"] <= last] == bt, "成交明細不同"
    if not b["stopped"]:
        assert all(b["now"][k] == v for k, v in a["now"].items()) and len(a["equity"]) == n


def test_constants_match_official():
    assert (A.PV, A.IM_RATIO, A.FEE, A.TAX, A.SLIP) == (VD.PV, VD.IMR, VD.FEE, VD.TAX, VD.SLIP)
    assert (A.LOCK, A.RISK_CUT, A.DD_ALERT) == (S.LOCK, VD.RISK_CUT, VD.DD_ALERT)


def test_same_as_daily_with_v1_signals():
    for seed in range(8):
        d, basis = synth(seed)
        pcr = [None] * len(d)
        lev, why, _ = S.signals([r[4] for r in d], pcr)
        same(*both(d, basis, lev, why))


def test_same_as_daily_high_leverage_and_crash():
    """高槓桿＋單日 −20%：會觸發斷頭、減碼、預備金補回"""
    for seed in range(6):
        d, basis = synth(100 + seed, vol=0.03, crash_at=150)
        lev = [6.0] * len(d); why = ["main"] * len(d)
        a, b = both(d, basis, lev, why)
        acts = {t["act"] for t in b["trades"]}
        assert "斷頭" in acts or "賣出" in acts
        same(a, b)


def test_profit_lock_happens_and_matches():
    d, basis = synth(7, vol=0.01)
    d = [(x[0], x[1] * (1 + i * 0.004), x[2] * (1 + i * 0.004), x[3] * (1 + i * 0.004), x[4] * (1 + i * 0.004)) for i, x in enumerate(d)]
    basis = {x[0]: {"idx": x[4], "fut": x[4], "ct": basis[x[0]]["ct"]} for x in d}
    lev = [3.0] * len(d); why = ["main"] * len(d)
    a, b = both(d, basis, lev, why)
    assert any(t["act"] == "獲利保留" for t in b["trades"])
    same(a, b)


def test_core_stops_at_zero():
    """核心多一條：資產歸零就停止（每日版沒有，兩者在歸零前完全相同）"""
    bars = [{"date": f"2026-01-{i + 1:02d}", "pc": 100.0, "o": 100.0, "h": 100.0, "l": 100.0, "c": 100.0, "roll": False, "L": 3} for i in range(3)]
    bars[1].update(pc=100.0, o=40.0, h=40.0, l=40.0, c=40.0)
    r = A.run(bars, cap=200_000, kind="PROXY_TX")
    assert r["stopped"] == "2026-01-02" and len(r["equity"]) == 2   # 歸零那天（如實記錄，可能是負的＝倒欠）之後不再交易
    assert r["equity"][-1][1] <= 0


# ---------------- 2027-01-01 第三輪 P1 補充測試 ----------------
def bar(d, pc, o, h=None, l=None, c=None, L=3.0, roll=False):
    c = o if c is None else c
    return {"date": d, "pc": pc, "o": o, "h": h or max(o, c), "l": l or min(o, c), "c": c, "roll": roll, "L": L, "why": "main"}


def test_hand_calculated_case():
    """人工可驗算：20 萬、L=3、開盤 20,000 → 想要 200000×3÷(20000×10)=3 口；
    成本每口 17＋20000×10×0.00002（=4）＋1×10（=10）＝31 元 → 3 口 93 元；收盤 20,100 → +3×10×100＝3,000
    第 2 天開盤 20,100（不動）、收盤 19,900 → −3×10×200＝−6,000"""
    bars = [bar("2026-01-05", 20000, 20000, c=20100), bar("2026-01-06", 20100, 20100, c=19900)]
    r = A.run(bars, cap=200_000, kind="PROXY_TX")
    assert r["trades"][0]["lots"] == 3
    assert r["equity"][0][1] == round(200_000 - 93 + 3000)
    # 第 2 天：權益 202,907 × 3 ÷ 201,000 = 3.03 → 仍 3 口，不交易
    assert r["equity"][1][1] == round(200_000 - 93 + 3000 - 6000) and len(r["trades"]) == 1


def test_rounding_half_up():
    """口數四捨五入（0.5 進位，不是銀行家捨入）：目標 0.5／1.5／2.5 口 → 1／2／3 口"""
    for want, exp in ((0.5, 1), (1.5, 2), (2.5, 3)):
        L = want * 20000 * 10 / 200_000
        r = A.run([bar("2026-01-05", 20000, 20000, L=L)], cap=200_000, kind="PROXY_TX")
        assert r["now"]["lots"] == exp, (want, r["now"]["lots"])


def test_data_quality_rejects_bad_input():
    """第四輪：不依賴 pytest（GPT 環境沒有 pytest 時這項會被略過）"""
    good = [bar("2026-01-05", 100, 100), bar("2026-01-06", 100, 101)]
    A.run(good, kind="PROXY_TX")
    for bad, why in (([good[0], dict(good[1], date="2026-01-05")], "重複"), ([good[1], good[0]], "順序"),
                     ([good[0], dict(good[1], pc=None)], "缺漏"), ([good[0], dict(good[1], o=float("nan"))], "缺漏"),
                     ([dict(good[0], h=90)], "矛盾")):
        try:
            A.run(bad, kind="PROXY_TX")
        except ValueError as e:
            assert why in str(e), (why, str(e))
        else:
            raise AssertionError(f"應拒絕：{why}")


def _boom_bars():
    """先大漲（觸發獲利保留）再大跌空手（交易帳戶不夠開一口）→ 看預備金怎麼處理"""
    bs, px, d = [], 10000.0, 0
    for k in range(60):                 # 每天 +2%，3 倍 → 會翻倍、鎖利
        o = px; c = px * 1.02; bs.append(bar(f"2026-{1 + d // 28:02d}-{1 + d % 28:02d}", px, o, c=c, L=3)); px = c; d += 1
    o = px * 0.55; bs.append(bar(f"2026-{1 + d // 28:02d}-{1 + d % 28:02d}", px, o, c=o, L=0)); px = o; d += 1   # 跳空 −45%
    for k in range(5):
        bs.append(bar(f"2026-{1 + d // 28:02d}-{1 + d % 28:02d}", px, px, L=3)); d += 1
    return bs


def test_reserve_modes():
    bs = _boom_bars()
    rf = A.run(bs, cap=200_000, kind="PROXY_TX", reserve_mode="refill")
    lk = A.run(bs, cap=200_000, kind="PROXY_TX", reserve_mode="locked")
    cp = A.run(bs, cap=200_000, kind="PROXY_TX", reserve_mode="compound")
    acts = lambda r: [t["act"] for t in r["trades"]]
    assert "獲利保留" in acts(rf) and "獲利保留" in acts(lk) and "獲利保留" not in acts(cp)
    assert all(a != "預備金補回" for a in acts(lk))          # 永久鎖定：不拿回
    assert lk["now"]["reserve"] >= rf["now"]["reserve"]      # 有限補回會把一部分預備金拿回交易
    if any(a == "預備金補回" for a in acts(rf)):                 # 每次補回都有紀錄（金額寫在 note）
        assert all("移回" in t["note"] for t in rf["trades"] if t["act"] == "預備金補回")
    assert cp["now"]["reserve"] == 0


def test_two_drawdowns_are_separate():
    """交易帳戶回撤（dd）和總資產回撤（dd_total）分開算：有預備金時總資產回撤比較小"""
    r = A.run(_boom_bars(), cap=200_000, kind="PROXY_TX", reserve_mode="locked")
    assert r["now"]["dd_max"] < r["now"]["dd_total_max"] <= 0


# ---------------- 極端情境（GPT 第三輪 ❷ 補充測試）----------------
def test_margin_hike_forces_fewer_lots():
    """保證金突然從 8.5% 調到 30%：隔天開盤口數被「權益 ÷ 保證金」上限壓下來"""
    bars = [bar("2026-01-05", 20000, 20000, L=3), bar("2026-01-06", 20000, 20000, L=3), bar("2026-01-07", 20000, 20000, L=3)]
    hike = lambda d: 0.30 if d >= "2026-01-06" else 0.085
    r = A.run(bars, cap=200_000, kind="PROXY_TX", imr=hike)
    lots = [e[2] for e in r["equity"]]
    assert lots[0] == 3 and lots[1] == int(r["equity"][0][1] // (20000 * 10 * 0.30))   # 199,907 ÷ 60,000 → 3；再提高看得更清楚
    hike2 = lambda d: 0.45 if d >= "2026-01-06" else 0.085
    r2 = A.run(bars, cap=200_000, kind="PROXY_TX", imr=hike2)
    assert [e[2] for e in r2["equity"]][1] == 2 and r2["trades"][1]["act"] == "賣出"      # 199,907 ÷ 90,000 → 2 口


def test_gap_down_open_reduces_lots():
    """夜盤消息、開盤跳空 −12%：6 倍槓桿開盤時權益大縮水 → 開盤就依新權益把口數減下來（不會等到收盤）"""
    bars = [bar("2026-01-05", 20000, 20000, L=6), bar("2026-01-06", 20000, 17600, h=17700, l=17500, c=17600, L=6)]
    r = A.run(bars, cap=200_000, kind="PROXY_TX")
    assert r["equity"][0][2] == 6 and r["trades"][1]["act"] == "賣出" and r["trades"][1]["date"] == "2026-01-06"
    assert r["now"]["lots"] == round(6 * (200_000 - 6 * 31 - 6 * 10 * 2400) / (17600 * 10))   # 依跳空後權益重算


def test_intraday_crash_liquidation():
    """開盤正常、盤中崩跌 −15%：6 倍槓桿觸及斷頭線（風險指標 < 25%）→ 以最低價 −2 點平倉"""
    bars = [bar("2026-01-05", 20000, 20000, L=6), bar("2026-01-06", 20000, 20000, h=20000, l=17000, c=17200, L=6)]
    r = A.run(bars, cap=200_000, kind="PROXY_TX")
    liq = [t for t in r["trades"] if t["act"] == "斷頭"]
    assert liq and liq[0]["px"] == 17000 and r["now"]["lots"] == 0


def test_roll_cost_charged():
    """轉倉日持有 n 口：扣 n × 2 ×（手續費＋滑價＋期交稅）"""
    b1 = bar("2026-01-05", 20000, 20000, L=3); b2 = bar("2026-01-06", 20000, 20000, L=3, roll=True)
    r0 = A.run([b1, dict(b2, roll=False)], cap=200_000, kind="PROXY_TX")
    r1 = A.run([b1, b2], cap=200_000, kind="PROXY_TX")
    cost = 3 * 2 * (17 + 1 * 10 + 20000 * 10 * 0.00002)
    assert abs((r0["equity"][-1][1] - r1["equity"][-1][1]) - cost) <= 1


def test_risk_cut_40pct_boundary():
    """收盤風險指標剛好在 40% 上下：高一點點不減碼、低一點點減一口（判斷用「小於」）"""
    # 開盤 1 口、權益 E0；收盤 c 時 E = E0 + 10(c − o)，門檻 = 0.40 × c × 10 × 0.085
    E0, o = 20000.0, 20000.0
    c_eq = (E0 - 10 * o) / (0.40 * 10 * 0.085 - 10)          # 解 E0 + 10(c−o) = 0.034c
    for dc, cut in ((+0.5, False), (-0.5, True)):
        c = c_eq + dc
        bars = [bar("2026-01-05", o, o, h=o, l=min(o, c), c=c, L=5.0)]      # L=5 → 開盤目標 0.5 口 → 四捨五入仍是 1 口
        r = A.run(bars, cap=E0, kind="PROXY_TX", start_lots=1, imr=0.085)
        assert any("40%" in t["note"] for t in r["trades"]) == cut, (dc, r["trades"])


def test_fees_and_scale():
    """成本越高權益越低；資金放大 10 倍，口數約放大 10 倍"""
    bars = [bar("2026-01-05", 20000, 20000, c=20100), bar("2026-01-06", 20100, 20100, c=20300)]
    lo = A.run(bars, cap=200_000, kind="PROXY_TX", fee=17)
    hi = A.run(bars, cap=200_000, kind="PROXY_TX", fee=60, slip=3)
    assert hi["now"]["equity"] < lo["now"]["equity"]
    big = A.run(bars, cap=2_000_000, kind="PROXY_TX")
    assert big["now"]["lots"] == 10 * lo["now"]["lots"]


def test_reserve_invest_mode_follows_index():
    """預備金買大盤（研究用）：翻倍鎖一半後，預備金要跟著大盤漲跌；不動用預備金時，交易帳戶和 refill 完全一樣"""
    bars, pc = [], 20000.0
    for k in range(60):
        c = pc * (1.03 if k < 30 else 0.995)
        bars.append({"date": f"2026-{1 + k // 28:02d}-{1 + k % 28:02d}", "pc": pc, "o": pc, "h": max(pc, c), "l": min(pc, c), "c": c, "roll": False, "L": 3.0})
        pc = c
    a = A.run(bars, cap=200_000, reserve_mode="refill", check=False)
    b = A.run(bars, cap=200_000, reserve_mode="invest", check=False)
    assert any(t["act"] == "獲利保留" for t in a["trades"])
    assert [e[2] for e in a["equity"]] == [e[2] for e in b["equity"]]          # 口數相同
    gap = [y[1] - x[1] for x, y in zip(a["equity"], b["equity"])]
    assert gap[29] > 0                      # 上漲期間：預備金跟著漲 → invest 總資產較多
    assert gap[-1] < gap[29]                # 下跌期間：預備金跟著跌 → 領先差距縮小
