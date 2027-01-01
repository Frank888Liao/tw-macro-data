# dashboard/：看板程式（版本控管副本）

2027-01-01 起，看板程式逐步從 claude.ai Project（tools/taifex-backtest/）搬到這裡做版本控管。
**目前排程仍從 Project 讀檔執行，這裡是副本；正式切換要等新舊並跑比對通過、使用者核准。**

已搬入：backtest.py、strategy.py、v1_daily.py、rotation.py、cands.js、run.py、pxdata.py、build_sim.py、sim_template.html、
txbt.py、txdata.py、v1_hist.py、stress.py、lab.js、act.js、build_page.py、tests/test_backend.py
尚未搬入：template.html／template.js 等前端樣板、market.py、macro.py、stock_info.py、nd.py、build_lab.py、lab_ui.js、資料檔（csv／json）等，清單見審查包的 Project檔案清單.md。

## 已知：v1 帳戶計算目前有 4 份
| 位置 | 用在哪 | 口數 | 和每日版的差異 |
|---|---|---|---|
| v1_daily.py paper() | 每日紙上交易（正式） | 四捨五入 | 基準；core/v1acct.py 已證明和它等價 |
| txbt.py run_f() | v1_hist.py 歷史快照、stress.py 壓力測試（看板上的 15 年達標機率） | 四捨五入 | 沒有「風險指標 < 40% 減碼」；斷頭時另扣手續費與稅 |
| lab.js runTX() | 研究室網頁、cands.js 候選紙上 | 捨去（cands.js 執行時換成四捨五入） | 預備金補回條件不同；無 40% 減碼 |
| backtest.py run() | 看板「策略比較」 | 捨去 | 加權指數代理、無預備金補回 |
統一計畫：全部改呼叫 core/v1acct.py，逐一用等價測試確認差異只來自已知規則。
