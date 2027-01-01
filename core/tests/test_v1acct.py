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
    assert [t for t in a["trades"] if t["date"] <= last] == b["trades"], "成交明細不同"
    if not b["stopped"]:
        assert a["now"] == b["now"] and len(a["equity"]) == n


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
