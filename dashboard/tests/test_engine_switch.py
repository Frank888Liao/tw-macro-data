"""txbt 引擎開關（2027-01-01，核心整合新舊並跑）：合成行情上 old 與 core 必須逐日相同；已知差異要能被 both 模式抓到"""
import os, sys, types
HERE = os.path.dirname(os.path.abspath(__file__)); DASH = os.path.dirname(HERE)
sys.path[:0] = [DASH, os.path.join(os.path.dirname(DASH), "core")]
import txbt


def rows(px, rolls=()):
    f, pc = [], px[0]
    for k, p in enumerate(px):
        f.append({"date": f"2026-{1 + k // 28:02d}-{1 + k % 28:02d}", "o": p, "h": p * 1.005, "l": p * 0.995, "c": p, "pc": pc, "roll": k in rolls})
        pc = p
    return f


def test_same_on_trend_with_lock_and_roll():
    px = [20000 * (1.01 ** k) for k in range(80)] + [20000 * 1.01 ** 79 * (0.99 ** k) for k in range(1, 40)]
    f = rows(px, rolls={20, 41, 62, 90}); sig = [3.0] * 80 + [0.0] * 39
    o = txbt.run_f(f, sig, 1, len(f), cap=200_000, lock=0.5, engine="old")
    c = txbt.run_f(f, sig, 1, len(f), cap=200_000, lock=0.5, engine="core")
    assert len(o[0]) == len(c[0]) and all(abs(a[1] - b[1]) <= 1 for a, b in zip(o[0], c[0]))
    assert o[1] == c[1] and abs(o[2] - c[2]) < 1e-6          # 轉倉次數與成本相同


def test_same_without_lock():
    px = [20000 + 50 * ((k * 7) % 13 - 6) for k in range(120)]
    f = rows(px); sig = [(2.0 if (k // 10) % 2 else 0.0) for k in range(120)]
    o = txbt.run_f(f, sig, 1, len(f), cap=200_000, engine="old"); c = txbt.run_f(f, sig, 1, len(f), cap=200_000, engine="core")
    assert all(abs(a[1] - b[1]) <= 1 for a, b in zip(o[0], c[0]))


def test_liquidation_cost_unified_and_ruin_difference_recorded():
    """帳務 1.0.1：盤中崩跌斷頭，舊版與核心都扣手續費＋期交稅、權益不壓到 0 → 每一天金額相同。
    帳戶歸零後：舊版多記一天再停止、核心當天就停止（已知差異②）→ both 模式要記下天數不同，回傳仍是舊版結果"""
    px = [20000.0] * 5
    f = rows(px); f[3] = dict(f[3], l=14000.0)                     # 第 3 天盤中跌 30%，4 倍槓桿 → 虧光
    sig = [4.0] * 5
    txbt.SHADOW.clear()
    r = txbt.run_f(f, sig, 1, len(f), cap=200_000, engine="both")
    o = txbt.run_f(f, sig, 1, len(f), cap=200_000, engine="old")
    sh = txbt.SHADOW[0]
    assert r == o and sh["diff_days"] == 0 and sh["days"] != sh["core_days"]
    c = txbt.run_f(f, sig, 1, len(f), cap=200_000, engine="core")
    assert c[0][-1][1] < 0                                          # 欠款照算，不壓到 0
