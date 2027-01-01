# 驗收總表（2027-01-01 起，GPT 第四輪建議）

用法：已經通過的項目交給自動測試持續確認（`python3 testdata/run_e2e.py`，沒有 pytest 也能跑）。人工審查只看**新增功能**和**被影響的項目**。
每一輪審查包都要附上這張表的最新版。狀態：✅ 通過（有自動測試）／🟡 部分／⬜ 未做。

## A. 成交真實性（research/sf/sfeng.py、space.py）

| 編號 | 驗收條件 | 狀態 | 自動測試 |
|---|---|---|---|
| A1 | 訊號日收盤決定、隔天開盤成交；報酬歸屬日期正確、跨年不漏不重複 | ✅ | test_year_end_not_leaked、test_year_end_lots |
| A2 | 移動停損／高點從實際成交價起算 | ✅ | test_fill_price_for_trailing_stop |
| A3 | 開盤鎖跌停不得賣；開盤跌停但有成交可以賣 | ✅ | test_cannot_sell_locked_limit_down、test_sellable_if_opens_limit_down_but_trades |
| A4 | 開盤鎖漲停不得買 | ✅ | test_gpt4_locked_limit_up_cannot_buy |
| A5 | 停牌（沒有開盤價）不得買賣，部位保留並持續佔曝險；復牌後重新檢查價格與容量 | ✅ | test_gpt4_halt_during_partial_exit_no_fake_fill、test_gpt4_halt_blocks_full_exit_without_capacity、test_halt_then_reopen_crash、test_no_fill_on_missing_price、test_suspended_entry_skipped |
| A6 | 估值價格（向前填補）和成交價格（當天原始開盤）分開 | ✅ | 同 A5 |
| A7 | 成交容量：不足一口就是 0 口；部分成交、分批出場 | ✅ | test_gpt4_zero_capacity_sells_nothing、test_gpt4_fractional_capacity_floor、test_capacity_limit_partial_and_no_fill、test_capacity_slow_exit |
| A8 | 連續跌停、分批出場途中跌停 | ✅ | test_three_limit_downs_in_a_row、test_gpt4_limit_down_during_partial_exit |
| A9 | 真實個股期契約成交量、當年上市標的、權息／減資 | ⬜ | 需使用者下載期交所資料 |

## B. 曝險與風控

| 編號 | 驗收條件 | 狀態 | 自動測試 |
|---|---|---|---|
| B1 | 賣不掉的部位佔用額度，新倉與加碼一起受策略上限限制 | ✅ | test_stuck_position_blocks_new_buy、test_gpt3_reduce_and_add_blocked、test_gpt3_keep_strategy_limit_40pct |
| B2 | 被動超限時禁止任何新倉與加碼 | ✅ | test_gpt3_passive_overlimit_blocks_all_adds |
| B3 | 額度不足時依排名取消，和欄位順序無關 | ✅ | test_gpt3_priority_by_rank_not_column_order、test_gpt3_lots_order_independent |
| B4 | 整數口取整後合併曝險 ≤ 上限 | ✅ | test_gpt3_lots_combined_exposure |
| B5 | 曝險檢查用扣掉交易成本後的權益 | ✅ | test_gpt4_exposure_after_cost |
| B6 | 三道檢查：名目曝險、保證金使用、壓力損失，取最嚴的 | ✅ | test_gpt4_three_checks_margin_and_stress |
| B7 | 策略上限必須事先設定；沒設定時不得用未來資料 | ✅ | test_gpt4_nosell_limit_no_lookahead；strategies.json 的 limits |
| B8 | 台指期：保證金上限、40% 減碼（邊界）、25% 斷頭、保證金調高、開盤跳空 | ✅ | test_risk_cut_40pct_boundary、test_intraday_crash_liquidation、test_margin_hike_forces_fewer_lots、test_gap_down_open_reduces_lots |
| B9 | 資產歸零就停止交易 | ✅ | test_equity_stops_at_zero、test_core_stops_at_zero |
| B10 | 同產業曝險上限 | ⬜ | |
| B11 | 無人值守時的自動降風險：資料過期／失敗／讀不到報告 → 禁止新倉、只允許減倉（券商斷線待券商串接） | 🟡 | test_apply_gate；dashboard/v1_daily.py 已接（GitHub 副本） |

## C. 台指期核心（core/v1acct.py）

| 編號 | 驗收條件 | 狀態 | 自動測試 |
|---|---|---|---|
| C1 | 和正式每日紙上交易（v1_daily.paper）逐日相同 | ✅ | test_same_as_daily_with_v1_signals、test_same_as_daily_high_leverage_and_crash、test_profit_lock_happens_and_matches |
| C2 | 常數和正式版一致 | ✅ | test_constants_match_official |
| C3 | 人工可驗算案例、四捨五入、成本與規模、轉倉成本 | ✅ | test_hand_calculated_case、test_rounding_half_up、test_fees_and_scale、test_roll_cost_charged |
| C4 | 預備金三模式、每次補回留紀錄；交易帳戶與總資產回撤分開 | ✅ | test_reserve_modes、test_two_drawdowns_are_separate |
| C5 | 舊副本（txbt.run_f）和核心在歷史與 1,000 條壓力路徑上相同 | ✅ | research/v1/compare_copies.py、stress_core.py（需完整資料，非自動測試） |
| C6 | 正式程式改用核心：txbt 引擎開關 V1_ENGINE＝old／core／both；v1_hist、stress 在 both 模式輸出新舊比對報告 | 🟡 | test_engine_switch.py（3 個）；真實資料 8 種組合逐日相同。lab.js（網頁實驗室）仍是獨立 JS 副本 |
| C7 | 斷頭成本統一（帳務 1.0.1，使用者核准）：四份副本都扣手續費＋期交稅、權益不壓到 0 | ✅ | test_liquidation_cost_unified_and_ruin_difference_recorded、test_intraday_crash_liquidation；Project 正式檔待第五輪後同步 |

## D. 資料品質

| 編號 | 驗收條件 | 狀態 | 自動測試 |
|---|---|---|---|
| D1 | 拒絕重複日期、亂序、缺前收、無效價格、高低價矛盾 | ✅ | test_data_quality_rejects_bad_input（第四輪起不依賴 pytest） |
| D2 | 研究程式缺少完整資料時直接報錯，不得默默用測試資料 | 🟡 | modes3.py、decompose.py 已加；其他研究程式待補 |
| D3 | 每個來源判斷最新／尚未公布／過期／失敗（含品質檢查：重複、亂序、缺欄、高低價矛盾、單日漲跌 > 10% 提醒） | ✅ | core/tests/test_datahealth.py（15 個） |
| D4 | 休市日只認清單（證交所排程＋手動），不自行推定；主要來源同一天全缺 → 提醒並維持禁止新倉 | ✅ | test_missing_all_market_data_is_never_assumed_holiday、test_known_holiday_is_skipped |
| D5 | GitHub 每日排程產生 data/health.json、更新 data/holidays.json | ✅ | tw-daily.yml |
| D6 | 看板畫面顯示資料狀態燈號 | ⬜ | 原型已有樣式，正式看板待介面整合 |

## E. 資金管理

| 編號 | 驗收條件 | 狀態 | 自動測試 |
|---|---|---|---|
| E1 | 合併績效一律用同一份 20 萬 | ✅ | strategies.json capital.rule |
| E2 | D 模式再平衡前檢查可移轉資金；不足時部分調整或延後 | ✅ | research/tests/test_modes3.py（4 個） |
| E3 | 風險指標同時列月底回撤、每日收盤回撤、最長回本天數 | ✅ | modes3.py 輸出（研究結果） |
| E4 | 盤中壓力回撤、最嚴重保證金不足 | 🟡 | 目前只有台指期最低風險指標 |
| E5 | E 風險平衡、F 共同資金池＋優先順序 | ⬜ | |
| E6 | 不同初始本金（20 萬～2,000 萬）的容量衰減表 | ⬜ | |

## F. 安全

| 編號 | 驗收條件 | 狀態 | 檢查方式 |
|---|---|---|---|
| F1 | 帳密、API 金鑰、憑證不得進 GitHub 或網頁 | ✅ | 每次打包掃描 ghp_／github_pat_／sk-／password=／api_key= |
| F2 | 預設模擬模式；正式交易需使用者明確授權 | ✅（目前沒有下單程式） | ARCHITECTURE.md |
| F3 | 正式規則凍結；改規則＝開新版本 | ✅ | strategies.json history |
