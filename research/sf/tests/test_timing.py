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
    # 100 元 × 2000 股 = 20 萬一口；100 萬想買 5 口，但 5 口名目 100 萬 > 扣費後權益 998,500（第四輪 P1-01）→ 4 口，費用 1200
    assert abs(r['eq'][-1] - (1_000_000 - 1200)) < 1e-6
    r2 = E.run_lots(S, W, cap=1_000_000, d0='2025-12-29', d1=None, mini=set())
    assert abs(r2['eq'][-1] - (1_000_000 - 1200 + 4 * 2000 * 10)) < 1e-6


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


# ---------------- 2027-01-01 第二輪（GPT 審查 P0-01 與補充測試）----------------
def mk2(oa, ob, ha=None, la=None):
    """兩檔股票 A、B 的合成資料（開＝收，除非另給高低）"""
    T = len(oa)
    S = mk(oa)
    O = np.column_stack([oa, ob]).astype(float)
    H = np.column_stack([ha if ha is not None else oa, ob]).astype(float)
    L = np.column_stack([la if la is not None else oa, ob]).astype(float)
    S.update(O=O, C=O.copy(), H=H, L=L, V=np.ones((T, 2)) * 1e6, codes=['A', 'B'], names={'A': 'A', 'B': 'B'})
    Of = E.ffill(O); r = np.zeros((T, 2)); r[:-1] = Of[1:] / Of[:-1] - 1
    S['R'] = r; S['Cf'] = E.ffill(O); S['E'] = np.ones((T, 2), bool)
    return S


def test_stuck_position_blocks_new_buy():
    """GPT 情境：最多 1 檔。第 1 天收盤要從 A 換 B，但 A 第 2 天整天鎖跌停賣不掉 →
    不能 A、B 各 100%（合計 200%）；B 這筆放棄，A 隔天賣掉。"""
    S = mk2([100, 100, 90, 85, 85], [50] * 5)
    SP.init(S)
    W = np.zeros((5, 2)); W[0, 0] = 1; W[1:, 1] = 1
    W2 = SP.nosell(W.copy())
    assert W2.sum(1).max() <= 1 + 1e-9, W2
    assert W2[1, 0] == 1 and W2[2, 0] == 0          # A 多抱一天
    assert W2[:, 1].sum() == 0                       # B 整筆放棄


def test_stuck_position_uses_free_slot_ok():
    """有空位時（最多 2 檔、原本只持 1 檔）賣不掉不影響新倉：合計仍 ≤ 100%"""
    S = mk2([100, 100, 90, 85, 85], [50] * 5)
    SP.init(S)
    W = np.zeros((5, 2)); W[0, 0] = 0.5; W[1:, 1] = 0.5
    W2 = SP.nosell(W.copy(), limit=1.0)                # 策略設定上限 100%（最多 2 檔、每檔 50%）
    assert W2[1, 0] == 0.5 and W2[1:, 1].sum() == 2.0   # B 照買（4 天 × 0.5）
    assert W2.sum(1).max() <= 1 + 1e-9


def test_three_limit_downs_in_a_row():
    """連續 3 天整天鎖跌停：要抱到第 4 天才賣得掉，吃下完整跌幅"""
    o = [100, 100, 90, 81, 72.9, 70, 70]
    S = mk(o, closes=o, highs=o, lows=o)
    SP.init(S)
    W = np.zeros((7, 1)); W[0:2, 0] = 1               # 第 1 天收盤（W[2]=0）決定出場
    W2 = SP.nosell(W.copy())
    assert list(W2[:, 0]) == [1, 1, 1, 1, 0, 0, 0], W2[:, 0]   # 第 2、3、4 天都鎖 → 第 5 天開盤 70 賣
    r = E.run(S, W2, 1.0, S['dates'][0], None)
    assert abs(r['eq'][-1] - (1 - 0.0015) * 0.70 * (1 - 0.0015)) < 1e-9


def test_halt_then_reopen_crash():
    """停牌期間想賣賣不掉；復牌大跌 −30% 要算進去，不能用停牌前的舊價格假裝賣掉"""
    o = [100, 100, np.nan, np.nan, 70, 70]
    S = mk(o)
    SP.init(S)
    W = np.zeros((6, 1)); W[0:2, 0] = 1               # 第 1 天收盤決定出場 → 第 2 天停牌
    W2 = SP.nosell(W.copy())
    assert list(W2[:, 0]) == [1, 1, 1, 1, 0, 0]       # 停牌兩天都抱著；復牌那天一字跌（高＝低）也賣不掉，第 5 天開盤 70 才賣
    r = E.run(S, W2, 1.0, S['dates'][0], None)
    assert r['eq'][-1] < 0.71


def test_no_fill_on_missing_price():
    """資料缺漏那天不能用舊價格成交：缺資料日進場的單放棄"""
    o = [100, 100, np.nan, 100, 100]
    S = mk(o)
    SP.init(S)
    W = np.zeros((5, 1)); W[1:4, 0] = 1               # 第 1 天收盤決定買 → 第 2 天沒有開盤價
    assert SP.nosell(W.copy()).sum() == 0
    W = np.zeros((5, 2)); W[1:4, 0] = 1
    S2 = mk2([100, 100, np.nan, 100, 100], [50] * 5); SP.init(S2)
    r = E.run_lots(S2, SP.nosell(W.copy()), cap=1_000_000, d0=S2['dates'][0], mini=set())
    assert r['eq'][-1] == 1_000_000                   # 整數口版也沒有成交


def test_equity_stops_at_zero():
    """資產歸零要停止：10 倍槓桿遇到 −15% 後不能變負數，也不能之後又翻正"""
    o = [100, 100, 85, 120, 150]
    S = mk(o)
    W = np.ones((5, 1))
    r = E.run(S, W, 10.0, S['dates'][0], None)
    assert min(r['eq']) >= 0 and r['eq'][-1] == 0


# ---------------- 2027-01-01 第三輪（GPT P0-01／P0-02 回歸測試）----------------
def test_gpt3_reduce_and_add_blocked():
    """GPT 第三輪：A50%、B50% → 要改成 A0%、B100%，A 鎖跌停賣不掉 → 不能 150%；B 的加碼被削回 50%"""
    S = mk2([100, 100, 90, 85, 85], [50] * 5)
    SP.init(S)
    W = np.zeros((5, 2)); W[0] = [.5, .5]; W[1:] = [0, 1]
    W2 = SP.nosell(W.copy(), limit=1.0)
    assert W2.sum(1).max() <= 1 + 1e-9, W2
    assert list(W2[1]) == [.5, .5]                    # A 賣不掉維持 50%，B 加碼削掉
    assert list(W2[2]) == [0, 1]                      # A 隔天賣掉，B 才加到 100%
    assert SP.NOSELL_LOG['cut_add'] == 1


def test_gpt3_keep_strategy_limit_40pct():
    """GPT 第三輪：策略上限只有 40%，不可被放寬成 100%"""
    S = mk2([100, 100, 90, 85, 85], [50] * 5)
    SP.init(S)
    W = np.zeros((5, 2)); W[0] = [.4, 0]; W[1:] = [0, .4]
    W2 = SP.nosell(W.copy())                          # 沒給上限 → 用實際出現過的最大 40%
    assert W2.sum(1).max() <= .4 + 1e-9
    W3 = SP.nosell(W.copy(), limit=0.4)
    assert (W3 == W2).all()


def test_gpt3_passive_overlimit_blocks_all_adds():
    """鎖住的部位本身就超過上限（被動超限）：當天禁止任何新倉與加碼，並記錄"""
    o = [100, 100, 90, 85, 85]
    S = mk(o, closes=o, highs=o, lows=o)
    S2 = mk2(o, [50] * 5)
    SP.init(S2)
    W = np.zeros((5, 2)); W[0] = [1.0, 0]; W[1:] = [0, .3]
    W2 = SP.nosell(W.copy(), limit=0.8)              # 上限 80%，A 100% 賣不掉 → 被動超限
    assert W2[1, 1] == 0 and SP.NOSELL_LOG['passive'] >= 1


def test_gpt3_priority_by_rank_not_column_order():
    """額度不夠時，依排名決定誰拿到；把股票清單順序打亂，結果不變"""
    S = mk2([100, 100, 90, 85, 85], [50] * 5)
    # 加第三檔 C，變成 3 欄
    S['O'] = np.column_stack([S['O'], [30.0] * 5]); S['C'] = S['O'].copy(); S['H'] = S['O'].copy(); S['L'] = S['O'].copy()
    S['H'][:, 0] = S['L'][:, 0] = S['O'][:, 0]
    S['Cf'] = S['O'].copy(); S['codes'] = ['A', 'B', 'C']; S['E'] = np.ones((5, 3), bool)
    SP.init(S)
    W = np.zeros((5, 3)); W[0, 0] = .5; W[1:, 1] = .5; W[1:, 2] = .5          # 要賣 A（鎖跌停）、買 B 和 C，上限 100%
    prio = np.zeros((5, 3)); prio[:, 1] = 1; prio[:, 2] = 2                  # C 排名較高
    W2 = SP.nosell(W.copy(), prio=prio, limit=1.0)
    assert W2[1, 2] == .5 and W2[:, 1].sum() == 0                          # C 拿到額度，B 放棄
    # 打亂欄位順序：C、A、B
    perm = [2, 0, 1]
    S3 = dict(S); S3.update(O=S['O'][:, perm], C=S['C'][:, perm], H=S['H'][:, perm], L=S['L'][:, perm], Cf=S['Cf'][:, perm], codes=[S['codes'][k] for k in perm])
    SP.init(S3)
    W3 = SP.nosell(W[:, perm].copy(), prio=prio[:, perm], limit=1.0)
    assert (W3 == W2[:, perm]).all()
    # 同分時用代號決定，也不受順序影響
    SP.init(S); Wa = SP.nosell(W.copy(), limit=1.0)
    SP.init(S3); Wb = SP.nosell(W[:, perm].copy(), limit=1.0)
    assert (Wb == Wa[:, perm]).all() and Wa[1, 1] == .5                     # 同分 → 代號 B 先拿


def test_gpt3_lots_combined_exposure():
    """GPT 第三輪：20 萬、兩檔各 50%、75 元 × 2000 股＝一口 15 萬（≤ 1.5 × 10 萬）→
    舊版兩檔都買（名目 30 萬＝150%）；新版取整後合併檢查，只買得下一檔"""
    S = mk2([75.0] * 5, [75.0] * 5)
    W = np.zeros((5, 2)); W[:, :] = .5
    r = E.run_lots(S, W, cap=200_000, d0=S['dates'][0], mini=set())
    assert r['max_expo_seen'] <= 1.0 + 1e-9 and r['reject'] >= 1
    r15 = E.run_lots(S, W, cap=200_000, d0=S['dates'][0], mini=set(), max_expo=1.5)
    assert r15['max_expo_seen'] <= 1.5 and r15['reject'] >= 1     # 第四輪：30 萬名目 > 1.5 ×（20 萬 − 450 元成本）→ 第二檔仍放不下
    r16 = E.run_lots(S, W, cap=200_000, d0=S['dates'][0], mini=set(), max_expo=1.51)
    assert 1.5 < r16['max_expo_seen'] <= 1.51                   # 明確允許 1.51 倍才兩檔都買


def test_gpt3_lots_order_independent():
    """額度只夠一檔：依排名決定；欄位順序打亂結果不變；同分用代號"""
    S = mk2([75.0] * 5, [75.0] * 5)
    W = np.zeros((5, 2)); W[:, :] = .5
    prio = np.zeros((5, 2)); prio[:, 1] = 1                 # B 排名高
    a = E.run_lots(S, W, cap=200_000, d0=S['dates'][0], mini=set(), prio=prio)
    S2 = dict(S); S2.update(O=S['O'][:, ::-1], C=S['C'][:, ::-1], Cf=S['Cf'][:, ::-1], H=S['H'][:, ::-1], L=S['L'][:, ::-1], codes=S['codes'][::-1])
    b = E.run_lots(S2, W[:, ::-1], cap=200_000, d0=S['dates'][0], mini=set(), prio=prio[:, ::-1])
    assert list(a['eq']) == list(b['eq'])


def test_capacity_limit_partial_and_no_fill():
    """成交容量：前 20 天成交量中位數 1 萬股 × 1% = 100 股 → 一般合約 2000 股買不到；小型 100 股買得到 1 口"""
    T = 30
    S = mk([50.0] * T); S['V'] = np.full((T, 1), 10_000.0)
    W = np.zeros((T, 1)); W[22:26, 0] = 1
    r = E.run_lots(S, W, cap=200_000, d0=S['dates'][0], mini=set(), cap_pct=0.01)
    assert r['eq'][-1] == 200_000 and r['cap_limited'] >= 1          # 一般合約：買不到
    r2 = E.run_lots(S, W, cap=200_000, d0=S['dates'][0], mini={'X'}, cap_pct=0.01)
    assert r2['cap_limited'] >= 1 and r2['eq'][-1] < 200_000          # 小型合約：只買到 1 口（付了手續費）


def test_capacity_slow_exit():
    """進場時成交量 10 萬股（1% → 1000 股＝10 口小型），之後萎縮到 1 萬股（1% → 100 股＝1 口）→ 10 口要分多天賣"""
    T = 60
    S = mk([50.0] * T); V = np.full((T, 1), 100_000.0); V[23:] = 10_000.0; S['V'] = V
    W = np.zeros((T, 1)); W[22:45, 0] = 1                              # 第 22 天收盤買，第 45 天收盤決定賣
    r = E.run_lots(S, W, cap=200_000, d0=S['dates'][0], mini={'X'}, cap_pct=0.01)
    assert r['cap_slow_exit'] >= 5                                      # 每天只賣 1 口，要賣很多天
    assert r['pos'][0] == 0                                             # 最後還是賣完


# ───────── 第四輪（GPT 2027-01-01）：停牌、容量歸零、成本後曝險 ─────────

def _exit_case(opens, highs=None, lows=None, vol_after=2_000.0, cap_pct=0.5):
    """第 22 天收盤決定買、第 23 天開盤買 40 口（小型 100 股，50 元 × 4000 股＝20 萬）；第 23 天起成交量萎縮，
    第 33 天起 20 日中位數＝萎縮後的量；第 35 天收盤決定全賣 → 第 36 天起每天最多賣 vol_after × cap_pct 股"""
    T = len(opens)
    S = mk(opens, highs=highs, lows=lows); V = np.full((T, 1), 200_000.0); V[23:] = vol_after; S['V'] = V
    W = np.zeros((T, 1)); W[22:36, 0] = 1
    return S, W, dict(cap=200_000, d0=S['dates'][0], mini={'X'}, cap_pct=cap_pct, stretch=10)


def test_gpt4_halt_during_partial_exit_no_fake_fill():
    """GPT 第四輪 P0-01：分批賣出途中停牌（開盤 NaN）→ 當天不得成交，持股和現金都不變；復牌後照容量繼續賣"""
    T = 70; o = [50.0] * T
    o[50] = np.nan                                             # 第 50 天停牌
    S, W, kw = _exit_case(o, vol_after=2_000.0, cap_pct=0.05)  # 20 日中位數 2000 股 × 5% = 100 股＝每天 1 口
    # 只跑到第 49 天（停牌前一天）與第 50 天（停牌日），比較持股
    a = E.run_lots(S, W, d1=S['dates'][49], **kw); b = E.run_lots(S, W, d1=S['dates'][50], **kw)
    assert a['pos'][0] > 0                                     # 停牌前還沒賣完
    assert b['pos'][0] == a['pos'][0] and b['cash'] == a['cash']   # 停牌日沒有任何成交
    assert b['blocked_halt'] == a['blocked_halt'] + 1
    c = E.run_lots(S, W, d1=S['dates'][51], **kw)
    assert c['pos'][0] == a['pos'][0] - 100                    # 復牌後每天 1 口繼續賣


def test_gpt4_halt_blocks_full_exit_without_capacity():
    """沒有容量限制時，停牌日的出場也不得用前一天價格成交"""
    o = [50.0] * 30; o[25] = np.nan; o[26] = 48.0
    S = mk(o); W = np.zeros((30, 1)); W[20:24, 0] = 1          # 第 24 天收盤決定賣 → 第 25 天開盤（停牌）
    r = E.run_lots(S, W, cap=200_000, d0=S['dates'][0], d1=S['dates'][25], mini={'X'})
    assert r['pos'][0] > 0 and r['blocked_halt'] == 1
    r2 = E.run_lots(S, W, cap=200_000, d0=S['dates'][0], d1=S['dates'][26], mini={'X'})
    assert r2['pos'][0] == 0                                   # 復牌日用 48 元賣出，不是停牌前的 50 元
    shares = r['pos'][0]; assert abs(r2['cash'] - (r['cash'] + shares * 48 * (1 - 0.0015))) < 1e-6
    # 復牌價 40 元（比前收跌 20%、開盤鎖跌停）→ 復牌當天也賣不掉
    S2 = mk([50.0] * 25 + [np.nan, 40.0, 40.0, 40.0, 40.0]); r3 = E.run_lots(S2, W, cap=200_000, d0=S2['dates'][0], d1=S2['dates'][26], mini={'X'})
    assert r3['pos'][0] > 0 and r3['blocked_limit'] == 1


def test_gpt4_zero_capacity_sells_nothing():
    """GPT 第四輪 P0-02：容量 0 → 一股都不賣（取消至少 1 口）"""
    T = 40; S, W, kw = _exit_case([50.0] * T, vol_after=0.0)
    before = E.run_lots(S, W, d1=S['dates'][35], **kw)         # 決定賣出那天收盤時的持股（成本算進去後是 39 口）
    r = E.run_lots(S, W, **kw)
    assert before['pos'][0] > 0 and r['pos'][0] == before['pos'][0] and r['cap_zero'] >= 1


def test_gpt4_fractional_capacity_floor():
    """容量 0.3／0.9 口 → 0；1.5 口 → 1；3.8 口 → 3（小型 100 股一口）"""
    for frac, lots in ((0.3, 0), (0.9, 0), (1.5, 1), (3.8, 3)):
        T = 45; S, W, kw = _exit_case([50.0] * T, vol_after=frac * 100 / 0.5)
        # 第 43 天開始 20 日中位數完全是萎縮後的量；只看那一天的賣出量
        a = E.run_lots(S, W, d1=S['dates'][42], **kw); b = E.run_lots(S, W, d1=S['dates'][43], **kw)
        assert a['pos'][0] - b['pos'][0] == lots * 100, (frac, a['pos'][0] - b['pos'][0])


def test_gpt4_limit_down_during_partial_exit():
    """分批賣出途中連續 3 天開盤鎖跌停 → 那 3 天不賣；之後恢復"""
    T = 60; o = [50.0] * T; h = list(o); l = list(o)
    px = 50.0
    for k in (45, 46, 47):
        px = round(px * 0.9, 2); o[k] = h[k] = l[k] = px
    for k in range(48, T): o[k] = h[k] = l[k] = px
    S, W, kw = _exit_case(o, highs=h, lows=l, vol_after=2_000.0, cap_pct=0.05)
    a = E.run_lots(S, W, d1=S['dates'][44], **kw); b = E.run_lots(S, W, d1=S['dates'][47], **kw)
    assert b['pos'][0] == a['pos'][0] and b['blocked_limit'] == a['blocked_limit'] + 3
    c = E.run_lots(S, W, d1=S['dates'][48], **kw)
    assert c['pos'][0] == a['pos'][0] - 100


def test_gpt4_locked_limit_up_cannot_buy():
    """開盤就鎖漲停 → 買不到"""
    o = [50.0] * 30; h = list(o); l = list(o); o[23] = h[23] = l[23] = 55.0
    for k in range(24, 30): o[k] = h[k] = l[k] = 55.0
    S = mk(o, highs=h, lows=l); W = np.zeros((30, 1)); W[22, 0] = 1
    r = E.run_lots(S, W, cap=200_000, d0=S['dates'][0], mini={'X'})
    assert r['eq'][-1] == 200_000 and r['pos'][0] == 0


def test_gpt4_exposure_after_cost():
    """GPT 第四輪 P1-01：20 萬、100 元、一口 2000 股＝名目 20 萬；扣成本後權益 199,700 → 曝險 100.15% > 100% → 不得成交"""
    S = mk([100.0] * 5); W = np.zeros((5, 1)); W[:, 0] = 1
    r = E.run_lots(S, W, cap=200_000, d0=S['dates'][0], mini=set())
    assert r['pos'][0] == 0 and r['reject'] >= 1 and r['cash'] == 200_000
    r2 = E.run_lots(S, W, cap=200_400, d0=S['dates'][0], mini=set())   # 多 400 元：200,400 − 300 = 200,100 ≥ 20 萬 → 可以
    assert r2['pos'][0] == 2000 and r2['max_expo_seen'] <= 1.0


def test_gpt4_three_checks_margin_and_stress():
    """GPT 第四輪問題 2：名目、保證金使用、壓力損失三道檢查都要過；有效上限＝最嚴的一道"""
    S = mk2([50.0] * 5, [50.0] * 5); W = np.zeros((5, 2)); W[:, :] = .5
    kw = dict(cap=200_000, d0=S['dates'][0], mini={'X', 'Y'}, stretch=10)
    r = E.run_lots(S, W, max_expo=3.0, max_margin_use=0.27, margin_rate=0.135, **kw)    # 保證金 27% ÷ 13.5% → 2 倍
    assert r['limit_by'] == '保證金使用' and r['eff_expo'] == 2.0 and r['max_expo_seen'] <= 2.0
    r = E.run_lots(S, W, max_expo=3.0, stress_drop=0.2, max_stress_loss=0.1, **kw)      # 跌 20% 最多虧 10% → 0.5 倍
    assert r['limit_by'] == '壓力損失' and r['max_expo_seen'] <= 0.5
    r = E.run_lots(S, W, **kw)
    assert r['limit_by'] == '名目曝險' and r['max_expo_seen'] <= 1.0


def test_gpt4_nosell_limit_no_lookahead():
    """GPT 第四輪 P1-07：沒設定上限時，早期不能用後面才出現的較大總權重"""
    S = mk2([100.0] * 6, [100.0] * 6); SP.init(S)
    W = np.zeros((6, 2)); W[1:3, 0] = .5; W[3:, :] = .5     # 前幾天總權重 0.5，第 3 天起才 1.0
    SP.nosell(W.copy(), None, None)
    assert SP.NOSELL_LOG['limit_source'].startswith('未設定')
    SP.nosell(W.copy(), None, 1.0)
    assert SP.NOSELL_LOG['limit_source'] == '策略設定 1'
