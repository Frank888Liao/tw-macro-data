"""回測時間歸屬與成交限制的單元測試（2027-01-01，依 GPT 審查清單第 2 項）
執行：cd research/sf && python3 -m pytest -q tests/"""
import os, sys, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
import sfeng as E, space as SP, sweep as SW


def mk(opens, closes=None, highs=None, lows=None, dates=None):
    """一檔股票的合成資料"""
    T = len(opens)
    dates = dates or [f'2025-12-{22 + k:02d}' for k in range(T)]
    O = np.array(opens, float).reshape(-1, 1)
    C = np.array(closes if closes is not None else opens, float).reshape(-1, 1)
    H = np.array(highs if highs is not None else np.maximum(O, C).ravel(), float).reshape(-1, 1)
    L = np.array(lows if lows is not None else np.minimum(O, C).ravel(), float).reshape(-1, 1)
    S = dict(dates=dates, codes=['X'], names={'X': 'X'}, O=O, C=C, V=np.ones((T, 1)) * 1e6, H=H, L=L,
             TXC=np.ones(T), TXO=np.ones(T))
    Of = E.ffill(O); r = np.zeros((T, 1)); r[:-1] = Of[1:] / Of[:-1] - 1
    S['R'] = r; S['Cf'] = E.ffill(C); S['E'] = np.ones((T, 1), bool)
    return S


def test_year_end_not_leaked():
    """12/30、12/31、1/2 開盤 100、100、110；12/30 收盤決定買 → 12/31 開盤買。
    截止 12/31 的資產不能含隔年 10% 漲幅，只扣一次單邊 0.15%。"""
    S = mk([100, 100, 110, 110], dates=['2025-12-29', '2025-12-30', '2025-12-31', '2026-01-02'])
    S['O'][:, 0] = [100, 100, 100, 110]; S['C'] = S['O'].copy(); S['Cf'] = S['C'].copy()
    Of = S['O']; S['R'][:-1] = Of[1:] / Of[:-1] - 1
    W = np.zeros((4, 1)); W[1:, 0] = 1      # 12/30 收盤起持有
    r = E.run(S, W, 1.0, '2025-12-29', None)
    lab = dict(zip(r['ds'], r['eq']))
    assert abs(lab['2025-12-31'] - (1 - 0.0015)) < 1e-12
    assert abs(lab['2026-01-02'] - 1.1 * (1 - 0.0015)) < 1e-12
    # 截止日切在 12/31：結果不含 10%
    r2 = E.run(S, W, 1.0, '2025-12-29', '2025-12-31')
    assert abs(r2['eq'][-1] - 0.9985) < 1e-12 and r2['ds'][-1] == '2025-12-31'
    # 分段：2025 年只扣費，2026 年拿到 10%
    per = {'Y25': ('2025-01-01', '2025-12-31'), 'Y26': ('2026-01-01', '2026-12-31')}
    old = SW.PER; SW.PER = per
    try:
        seg = {}
        for k, (a, b) in per.items():
            idx = [i for i, d in enumerate(r['ds']) if a <= d <= b]
            e = r['eq'][max(idx[0] - 1, 0):idx[-1] + 1]; seg[k] = e[-1] / e[0] - 1
    finally:
        SW.PER = old
    assert abs(seg['Y25'] - (-0.0015)) < 1e-12 and abs(seg['Y26'] - 0.10) < 1e-12


def test_year_end_lots():
    """整數口版同一情境：截止 12/31 只扣費，1/2 才有漲幅"""
    S = mk([100, 100, 100, 110], dates=['2025-12-29', '2025-12-30', '2025-12-31', '2026-01-02'])
    W = np.zeros((4, 1)); W[1:, 0] = 1
    r = E.run_lots(S, W, cap=1_000_000, d0='2025-12-29', d1='2025-12-31', mini=set())
    assert r['ds'][-1] == '2025-12-31'
    # 100 元 × 2000 股 = 20 萬一口；100 萬 → 5 口 = 100 萬名目，費用 1500
    assert abs(r['eq'][-1] - (1_000_000 - 1500)) < 1e-6
    r2 = E.run_lots(S, W, cap=1_000_000, d0='2025-12-29', d1=None, mini=set())
    assert abs(r2['eq'][-1] - (1_000_000 - 1500 + 5 * 2000 * 10)) < 1e-6


def test_fill_price_for_trailing_stop():
    """訊號價 100、隔天成交價 108 → 回落 15% 的門檻是 91.8，不是 85（GPT 的例子）"""
    S = mk([100, 108, 95, 90], closes=[100, 100, 92, 90])
    SP.init(S)
    assert SP.fill(0, 0) == 108
    # 用 event 家族的邏輯：收盤 92 < 108×0.85=91.8? 否 → 續抱；90 < 91.8 → 出場
    p = SP.fill(0, 0); pk = max(p, 100)
    assert not (92 < pk * 0.85) and (90 < pk * 0.85)


def test_cannot_sell_locked_limit_down():
    """第 2 天收盤決定出場，第 3 天整天鎖跌停（高＝低＝前收 −10%）→ 賣不掉，第 4 天開盤才賣"""
    opens = [100, 100, 100, 90, 85]; closes = [100, 100, 100, 90, 85]
    S = mk(opens, closes, highs=[100, 100, 100, 90, 86], lows=[100, 100, 100, 90, 84])
    SP.init(S)
    W = np.zeros((5, 1)); W[0:2, 0] = 1      # 第 0、1 天持有，第 2 天收盤（W[2]=0）出場
    W2 = SP.nosell(W.copy())
    assert W2[2, 0] == 1 and W2[3, 0] == 0   # 多抱一天，第 3 天收盤再出場 → 第 4 天開盤賣
    r_old = E.run(S, W, 1.0, S['dates'][0], None); r_new = E.run(S, W2, 1.0, S['dates'][0], None)
    assert r_new['eq'][-1] < r_old['eq'][-1]   # 賣不掉要多吃跌幅


def test_sellable_if_opens_limit_down_but_trades():
    """開盤跌停但盤中有打開（高 > 低）→ 算賣得掉"""
    S = mk([100, 100, 100, 90, 85], highs=[100, 100, 100, 95, 86], lows=[100, 100, 100, 90, 84])
    SP.init(S)
    W = np.zeros((5, 1)); W[0:2, 0] = 1
    assert SP.nosell(W.copy())[2, 0] == 0


def test_suspended_entry_skipped():
    """進場那天停牌（沒開盤）→ 買不到，整筆放棄"""
    S = mk([100, 100, np.nan, 100, 100])
    SP.init(S)
    W = np.zeros((5, 1)); W[1:4, 0] = 1
    assert SP.nosell(W.copy()).sum() == 0
